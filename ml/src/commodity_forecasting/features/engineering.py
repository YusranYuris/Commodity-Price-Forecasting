# Build forecast features from cleaned price histories and check for temporal leakage.
import pandas as pd

from commodity_forecasting.config import (
    GROUP_KEYS,
    FEATURE_COLUMNS,
    LAG_PERIODS,
    CHANGE_PERIODS,
    MIN_OBSERVED_COUNT_20,
)


# Compute calendar and price-history features using only data through each forecast origin.
def build_features(data: pd.DataFrame) -> pd.DataFrame:
    df = data.copy()

    df = df.sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)

    # Current price and calendar features
    df["price_t"] = df["price_history"]

    df["day_of_week"] = df["date"].dt.dayofweek
    df["day_of_month"] = df["date"].dt.day
    df["month"] = df["date"].dt.month
    df["week_of_year"] = (
        df["date"].dt.isocalendar().week.astype(int)
    )

    df["price_is_imputed"] = (
        df["price_is_imputed"].astype(int)
    )

    # Count only actual prices toward the minimum history coverage.
    df["_is_observed"] = df["price"].notna().astype(int)

    grouped = df.groupby(GROUP_KEYS, sort=False)

    # Lag features
    for period in LAG_PERIODS:
        df[f"lag_{period}"] = (
            grouped["price_t"].shift(period)
        )

    # Rolling mean
    for window in [5, 10, 20]:
        df[f"rolling_mean_{window}"] = (
            grouped["price_t"].transform(
                lambda s: s.rolling(
                    window, min_periods=window
                ).mean()
            )
        )

    # Rolling statistics
    for window in [5, 20]:
        df[f"rolling_std_{window}"] = (
            grouped["price_t"].transform(
                lambda s: s.rolling(
                    window, min_periods=window
                ).std()
            )
        )

        df[f"rolling_min_{window}"] = (
            grouped["price_t"].transform(
                lambda s: s.rolling(
                    window, min_periods=window
                ).min()
            )
        )

        df[f"rolling_max_{window}"] = (
            grouped["price_t"].transform(
                lambda s: s.rolling(
                    window, min_periods=window
                ).max()
            )
        )

    # Price momentum
    for period in CHANGE_PERIODS:
        df[f"price_change_pct_{period}"] = (
            df["price_t"] / df[f"lag_{period}"] - 1
        ) * 100

    # Data quality features
    for window in [5, 20]:
        df[f"observed_count_{window}"] = (
            grouped["_is_observed"].transform(
                lambda s: s.rolling(
                    window, min_periods=window
                ).sum()
            )
        )

    # Feature readiness
    df["feature_ready"] = (
        df[FEATURE_COLUMNS].notna().all(axis=1)
        & (
            df["observed_count_20"]
            >= MIN_OBSERVED_COUNT_20
        )
    )

    df = df.drop(columns="_is_observed")

    return df


# Rebuild features on truncated history to check that later rows have no effect.
def validate_feature_causality(
    cleaned_data: pd.DataFrame,
    full_features: pd.DataFrame,
    cutoff_date: str,
) -> None:
    cutoff = pd.Timestamp(cutoff_date)

    historical_data = cleaned_data.loc[
        cleaned_data["date"] <= cutoff
    ].copy()

    historical_features = build_features(historical_data)

    comparison_columns = [
        "date",
        "market_type",
        *FEATURE_COLUMNS,
        "feature_ready",
    ]

    expected = full_features.loc[
        full_features["date"] <= cutoff,
        comparison_columns,
    ].reset_index(drop=True)

    actual = historical_features[
        comparison_columns
    ].reset_index(drop=True)

    pd.testing.assert_frame_equal(
        actual,
        expected,
        check_dtype=False,
        check_exact=False,
        rtol=1e-8,
        atol=1e-7,
    )