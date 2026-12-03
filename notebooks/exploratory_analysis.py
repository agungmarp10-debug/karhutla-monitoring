import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
import numpy as np

from transform_silver import get_connection
from statsmodels.stats.outliers_influence import variance_inflation_factor
from patsy import dmatrix
from scipy.stats import norm



def load_model_data():
    query = """
        SELECT
            province_name,
            observation_date,
            hotspot_count,
            avg_temperature_30d,
            cumulative_rainfall_30d,
            avg_humidity_30d,
            cpo_price_30d,
            cpo_price_90d,
            cpo_price_180d,
            cpo_change_30d,
            cpo_change_90d,
            cpo_change_180d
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
    """

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query)
            columns = [col.name for col in cursor.description]
            df = pd.DataFrame(
                cursor.fetchall(),
                columns=columns
            )

    df["observation_date"] = pd.to_datetime(
        df["observation_date"]
    )

    df["month"] = df["observation_date"].dt.month

    numeric_columns = [
        "avg_temperature_30d",
        "cumulative_rainfall_30d",
        "avg_humidity_30d",
        "cpo_price_30d",
        "cpo_price_90d",
        "cpo_price_180d",
        "cpo_change_30d",
        "cpo_change_90d",
        "cpo_change_180d"
    ]

    df[numeric_columns] = df[numeric_columns].astype(float)

    return df


def run_poisson_regression(df):
    formula = """
        hotspot_count ~
        avg_temperature_30d +
        cumulative_rainfall_30d +
        avg_humidity_30d +
        cpo_price_90d +
        C(province_name) +
        C(month)
    """

    model = smf.glm(
        formula=formula,
        data=df,
        family=sm.families.Poisson()
    ).fit()

    print(model.summary())

    dispersion = model.pearson_chi2 / model.df_resid

    print(f"\nDispersion ratio: {dispersion:.2f}")

    return model

def run_negative_binomial_regression(df):
    formula = """
        hotspot_count ~
        avg_temperature_30d +
        cumulative_rainfall_30d +
        avg_humidity_30d +
        cpo_price_90d +
        C(province_name) +
        C(month)
    """

    model = smf.negativebinomial(
        formula=formula,
        data=df
    ).fit(maxiter=300)

    print(model.summary())

    print(f"\nAlpha: {model.params['alpha']:.4f}")
    print(f"AIC: {model.aic:.2f}")
    print(f"BIC: {model.bic:.2f}")
    print(f"Converged: {model.mle_retvals['converged']}")

    return model

def check_multicollinearity(df):
    variables = [
        "avg_temperature_30d",
        "cumulative_rainfall_30d",
        "avg_humidity_30d",
        "cpo_price_90d"
    ]

    print("\nExplanatory Variable Correlation Matrix")
    print(df[variables].corr().round(3))

def compare_model_specifications(df):
    df = df.copy()

    variables = [
        "avg_temperature_30d",
        "cumulative_rainfall_30d",
        "avg_humidity_30d",
        "cpo_price_90d"
    ]

    for col in variables:
        df[col] = (
            (df[col] - df[col].mean()) / df[col].std()
        )

    formulas = {
        "Model A - All variables": """
            hotspot_count ~
            avg_temperature_30d +
            cumulative_rainfall_30d +
            avg_humidity_30d +
            cpo_price_90d +
            C(province_name) +
            C(month)
        """,

        "Model B - Without humidity": """
            hotspot_count ~
            avg_temperature_30d +
            cumulative_rainfall_30d +
            cpo_price_90d +
            C(province_name) +
            C(month)
        """,

        "Model C - Without rainfall": """
            hotspot_count ~
            avg_temperature_30d +
            avg_humidity_30d +
            cpo_price_90d +
            C(province_name) +
            C(month)
        """
    }

    for name, formula in formulas.items():
        model = smf.negativebinomial(
            formula=formula,
            data=df
        ).fit(
            method="bfgs",
            maxiter=500,
            disp=False
        )

        print(f"\n{name}")
        print(f"AIC: {model.aic:.2f}")
        print(f"BIC: {model.bic:.2f}")
        print(f"Alpha: {model.params['alpha']:.4f}")
        print(f"Converged: {model.mle_retvals['converged']}")

        results = pd.DataFrame({
            "coefficient": model.params,
            "p_value": model.pvalues
        })

        print(results.reindex(variables).round(6))

def compare_cpo_models(df):
    df = df.copy()

    weather_variables = [
        "avg_temperature_30d",
        "cumulative_rainfall_30d",
        "avg_humidity_30d"
    ]

    cpo_variables = [
        "cpo_price_30d",
        "cpo_price_90d",
        "cpo_price_180d",
        "cpo_change_30d",
        "cpo_change_90d",
        "cpo_change_180d"
    ]

    all_variables = weather_variables + cpo_variables

    # Standardize before regression
    standard_deviations = df[all_variables].std()

    for col in all_variables:
        df[col] = (
            (df[col] - df[col].mean())
            / standard_deviations[col]
        )

    results = []

    for cpo_variable in cpo_variables:

        formula = f"""
            hotspot_count ~
            avg_temperature_30d +
            cumulative_rainfall_30d +
            avg_humidity_30d +
            {cpo_variable} +
            C(province_name) +
            C(month)
        """

        model = smf.negativebinomial(
            formula=formula,
            data=df
        ).fit(
            method="bfgs",
            maxiter=500,
            disp=False
        )

        results.append({
            "variable": cpo_variable,
            "coefficient_standardized":
                model.params[cpo_variable],
            "coefficient_original":
                model.params[cpo_variable]
                / standard_deviations[cpo_variable],
            "p_value": model.pvalues[cpo_variable],
            "AIC": model.aic,
            "BIC": model.bic,
            "alpha": model.params["alpha"],
            "converged": model.mle_retvals["converged"]
        })

    results_df = pd.DataFrame(results)

    print("\nCPO Regression Model Comparison")
    print(results_df.round(6).to_string(index=False))

    return results_df

def check_vif(df):
    formula = """
        avg_temperature_30d +
        cumulative_rainfall_30d +
        avg_humidity_30d +
        cpo_price_30d +
        C(province_name) +
        C(month)
    """

    X = dmatrix(
        formula,
        data=df,
        return_type="dataframe"
    )

    variables = [
        "avg_temperature_30d",
        "cumulative_rainfall_30d",
        "avg_humidity_30d",
        "cpo_price_30d"
    ]

    results = []

    for variable in variables:
        index = X.columns.get_loc(variable)

        results.append({
            "variable": variable,
            "VIF": variance_inflation_factor(
                X.values, index
            )
        })

    results_df = pd.DataFrame(results)

    print("\nVariance Inflation Factor")
    print(results_df.round(4).to_string(index=False))

def run_final_regression(df):
    df = df.copy()

    variables = [
        "avg_temperature_30d",
        "cumulative_rainfall_30d",
        "avg_humidity_30d",
        "cpo_price_30d"
    ]

    standard_deviations = df[variables].std()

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
        data=df
    ).fit(
        method="bfgs",
        maxiter=500,
        disp=False
    )

    if not model.mle_retvals["converged"]:
        raise RuntimeError("Regression failed to converge.")

    # Convert parameters to NumPy array
    params = model.params.to_numpy()

    # Calculate observation-level scores
    scores = model.model.score_obs(params)

    # Aggregate scores by observation date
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

    # HAC covariance with a 30-day bandwidth
    maxlags = 30

    meat = daily_scores.T @ daily_scores

    for lag in range(1, maxlags + 1):
        weight = 1 - lag / (maxlags + 1)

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

    robust_se = pd.Series(
        np.sqrt(np.diag(covariance)),
        index=model.params.index
    )

    results = []

    for variable in variables:
        coefficient = (
            model.params[variable]
            / standard_deviations[variable]
        )

        se = (
            robust_se[variable]
            / standard_deviations[variable]
        )

        z_score = coefficient / se

        p_value = 2 * norm.sf(abs(z_score))

        increment = {
            "avg_temperature_30d": 1,
            "cumulative_rainfall_30d": 10,
            "avg_humidity_30d": 1,
            "cpo_price_30d": 100
        }[variable]

        results.append({
            "variable": variable,
            "coefficient": coefficient,
            "original_p_value": model.pvalues[variable],
            "robust_p_value": p_value,
            "increment": increment,
            "effect_pct": 100 * np.expm1(
                coefficient * increment
            ),
            "ci_lower_pct": 100 * np.expm1(
                (coefficient - 1.96 * se) * increment
            ),
            "ci_upper_pct": 100 * np.expm1(
                (coefficient + 1.96 * se) * increment
            )
        })

    results_df = pd.DataFrame(results)

    print("\nFinal Negative Binomial Regression")
    print(f"Observations: {len(df)}")
    print(f"AIC: {model.aic:.2f}")
    print(f"Alpha: {model.params['alpha']:.4f}")
    print(f"Converged: {model.mle_retvals['converged']}")
    print(f"HAC bandwidth: {maxlags} days")

    print(results_df.round(6).to_string(index=False))

    return results_df

if __name__ == "__main__":
    df = load_model_data()

    print(f"Total model records: {len(df)}")

    run_final_regression(df)