import pandas as pd
import numpy as np
import statsmodels.formula.api as smf

from scipy.stats import norm
from transform_silver import get_connection


MODEL_NAME = "Negative Binomial Regression"
HAC_BANDWIDTH = 30

VARIABLES = {
    "avg_temperature_30d": {
        "label": "Average Temperature (30 Days)",
        "increment": 1,
        "unit": "°C"
    },
    "cumulative_rainfall_30d": {
        "label": "Cumulative Rainfall (30 Days)",
        "increment": 10,
        "unit": "mm"
    },
    "avg_humidity_30d": {
        "label": "Average Humidity (30 Days)",
        "increment": 1,
        "unit": "percentage point"
    },
    "cpo_price_30d": {
        "label": "CPO Price (30-Day Lag)",
        "increment": 100,
        "unit": "MYR/tonne"
    }
}


def load_model_data():
    query = """
        SELECT
            province_name,
            observation_date,
            hotspot_count,
            avg_temperature_30d,
            cumulative_rainfall_30d,
            avg_humidity_30d,
            cpo_price_30d
        FROM gold.mart_fire_monitoring
        WHERE fire_coverage_complete = TRUE
            AND hotspot_count IS NOT NULL
            AND avg_temperature_30d IS NOT NULL
            AND cumulative_rainfall_30d IS NOT NULL
            AND avg_humidity_30d IS NOT NULL
            AND cpo_price_30d IS NOT NULL
            AND cpo_price_90d IS NOT NULL
            AND cpo_price_180d IS NOT NULL
            AND cpo_change_30d IS NOT NULL
            AND cpo_change_90d IS NOT NULL
            AND cpo_change_180d IS NOT NULL
        ORDER BY observation_date, province_name
    """

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query)

            columns = [
                col.name for col in cursor.description
            ]

            df = pd.DataFrame(
                cursor.fetchall(),
                columns=columns
            )

    if df.empty:
        raise RuntimeError(
            "No eligible regression data available."
        )

    df["observation_date"] = pd.to_datetime(
        df["observation_date"]
    )

    df["month"] = df["observation_date"].dt.month

    variables = list(VARIABLES)

    df[variables] = df[variables].astype(float)

    if not np.isfinite(df[variables].to_numpy()).all():
        raise RuntimeError(
            "Invalid explanatory variable values."
        )

    print(f"Loaded {len(df)} model records.")

    return df


def calculate_hac_covariance(model, df):
    params = model.params.to_numpy()

    scores = model.model.score_obs(params)

    daily_scores = pd.DataFrame(scores)

    daily_scores["date"] = (
        df["observation_date"].to_numpy()
    )

    daily_scores = (
        daily_scores.groupby("date")
        .sum()
        .sort_index()
        .asfreq("D", fill_value=0)
        .to_numpy()
    )

    if len(daily_scores) <= HAC_BANDWIDTH:
        raise RuntimeError(
            "Insufficient dates for HAC estimation."
        )

    meat = daily_scores.T @ daily_scores

    for lag in range(1, HAC_BANDWIDTH + 1):
        weight = 1 - lag / (HAC_BANDWIDTH + 1)

        gamma = (
            daily_scores[lag:].T
            @ daily_scores[:-lag]
        )

        meat += weight * (gamma + gamma.T)

    bread = np.linalg.inv(
        -model.model.hessian(params)
    )

    covariance = bread @ meat @ bread.T

    if not np.isfinite(covariance).all():
        raise RuntimeError("Invalid HAC covariance.")

    if np.any(np.diag(covariance) <= 0):
        raise RuntimeError("Invalid HAC variance.")

    return covariance


def run_final_regression(df):
    df = df.copy()

    variables = list(VARIABLES)

    standard_deviations = df[variables].std()

    if (
        not np.isfinite(standard_deviations).all()
        or (standard_deviations <= 0).any()
    ):
        raise RuntimeError(
            "Invalid explanatory variable variation."
        )

    # Standardize explanatory variables
    for col in variables:
        df[col] = (
            (df[col] - df[col].mean())
            / standard_deviations[col]
        )

    formula = """
        hotspot_count ~
        avg_temperature_30d +
        cumulative_rainfall_30d +
        avg_humidity_30d +
        cpo_price_30d +
        C(province_name) +
        C(month)
    """

    model = smf.negativebinomial(
        formula=formula,
        data=df,
        missing="raise"
    ).fit(
        method="bfgs",
        maxiter=500,
        disp=False
    )

    if not model.mle_retvals["converged"]:
        raise RuntimeError(
            "Negative Binomial regression failed to converge."
        )

    if (
        not np.isfinite(model.params).all()
        or not np.isfinite(model.aic)
        or model.params["alpha"] <= 0
    ):
        raise RuntimeError("Invalid regression estimates.")

    covariance = calculate_hac_covariance(model, df)

    robust_se = pd.Series(
        np.sqrt(np.diag(covariance)),
        index=model.params.index
    )

    results = []

    for variable, metadata in VARIABLES.items():

        coefficient = (
            model.params[variable]
            / standard_deviations[variable]
        )

        se = (
            robust_se[variable]
            / standard_deviations[variable]
        )

        p_value = 2 * norm.sf(
            abs(coefficient / se)
        )

        increment = metadata["increment"]

        results.append({
            "variable": variable,
            "variable_label": metadata["label"],
            "coefficient": float(coefficient),
            "original_p_value": float(
                model.pvalues[variable]
            ),
            "robust_p_value": float(p_value),
            "increment": float(increment),
            "increment_unit": metadata["unit"],
            "effect_pct": float(
                100 * np.expm1(
                    coefficient * increment
                )
            ),
            "ci_lower_pct": float(
                100 * np.expm1(
                    (coefficient - 1.96 * se)
                    * increment
                )
            ),
            "ci_upper_pct": float(
                100 * np.expm1(
                    (coefficient + 1.96 * se)
                    * increment
                )
            ),
            "model_name": MODEL_NAME,
            "model_records": len(df),
            "model_aic": float(model.aic),
            "model_alpha": float(
                model.params["alpha"]
            ),
            "hac_bandwidth": HAC_BANDWIDTH,
            "earliest_date": (
                df["observation_date"].min().date()
            ),
            "latest_date": (
                df["observation_date"].max().date()
            )
        })

    results_df = pd.DataFrame(results)

    numeric_results = results_df.select_dtypes(
        include="number"
    )

    if not np.isfinite(numeric_results.to_numpy()).all():
        raise RuntimeError(
            "Non-finite regression results."
        )

    print("\nNegative Binomial Regression Completed")
    print(f"Observations: {len(df)}")
    print(f"AIC: {model.aic:.2f}")
    print(f"Alpha: {model.params['alpha']:.4f}")
    print(f"HAC bandwidth: {HAC_BANDWIDTH} days")

    print(
        results_df[[
            "variable",
            "effect_pct",
            "robust_p_value",
            "ci_lower_pct",
            "ci_upper_pct"
        ]].round(6).to_string(index=False)
    )

    return results_df


def save_regression_results(results_df):
    query = """
        INSERT INTO gold.mart_regression_results (
            variable,
            variable_label,
            coefficient,
            original_p_value,
            robust_p_value,
            increment,
            increment_unit,
            effect_pct,
            ci_lower_pct,
            ci_upper_pct,
            model_name,
            model_records,
            model_aic,
            model_alpha,
            hac_bandwidth,
            earliest_date,
            latest_date
        )
        VALUES (
            %(variable)s,
            %(variable_label)s,
            %(coefficient)s,
            %(original_p_value)s,
            %(robust_p_value)s,
            %(increment)s,
            %(increment_unit)s,
            %(effect_pct)s,
            %(ci_lower_pct)s,
            %(ci_upper_pct)s,
            %(model_name)s,
            %(model_records)s,
            %(model_aic)s,
            %(model_alpha)s,
            %(hac_bandwidth)s,
            %(earliest_date)s,
            %(latest_date)s
        )
    """

    records = results_df.to_dict(orient="records")

    with get_connection() as conn:
        with conn.cursor() as cursor:

            cursor.execute(
                "DELETE FROM gold.mart_regression_results"
            )

            cursor.executemany(query, records)

        conn.commit()

    print(f"Saved {len(records)} regression results.")


def run_analysis():
    df = load_model_data()

    results = run_final_regression(df)

    save_regression_results(results)

    print("Regression analysis completed successfully.")


if __name__ == "__main__":
    run_analysis()