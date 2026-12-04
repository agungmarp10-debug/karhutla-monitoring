import pandas as pd
from patsy import dmatrix
from statsmodels.stats.outliers_influence import variance_inflation_factor
from analyze_fire import load_model_data, VARIABLES

df = load_model_data()

variables = list(VARIABLES)

# 1. Correlation matrix
print("\nCORRELATION MATRIX")
print(df[variables].corr().round(3))

# 2. VIF including province and month fixed effects
X = dmatrix(
    "avg_temperature_30d + "
    "cumulative_rainfall_30d + "
    "avg_humidity_30d + "
    "cpo_price_30d + "
    "C(province_name) + C(month)",
    data=df,
    return_type="dataframe"
)

vif = pd.DataFrame({
    "variable": variables,
    "VIF": [
        variance_inflation_factor(
            X.to_numpy(),
            X.columns.get_loc(col)
        )
        for col in variables
    ]
})

print("\nVARIANCE INFLATION FACTOR")
print(vif.round(3).to_string(index=False))