import numpy as np
import pandas as pd

from commodity_forecasting.config import (
    GROUP_KEYS,
    HORIZONS,
    SPLIT_PERIODS,
)


def build_targets(data: pd.DataFrame) -> pd.DataFrame:
    df = data.copy()

    df = df.sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)

    grouped = df.groupby(GROUP_KEYS, sort=False)

    for horizon in HORIZONS:
        date_column = f"target_date_h{horizon}"
        price_column = f"target_price_h{horizon}"

        # Future reporting date and actual price
        df[date_column] = grouped["date"].shift(-horizon)
        df[price_column] = grouped["price"].shift(-horizon)

        target_period = grouped["reporting_period"].shift(
            -horizon
        )

        available = df[date_column].notna()

        period_difference = (
            target_period - df["reporting_period"]
        )

        if not period_difference[available].eq(horizon).all():
            raise ValueError(
                f"Invalid reporting period for H+{horizon}"
            )

    return df


def assign_temporal_splits(
    data: pd.DataFrame,
) -> pd.DataFrame:
    df = data.copy()

    for horizon in HORIZONS:
        target_date = df[f"target_date_h{horizon}"]
        target_price = df[f"target_price_h{horizon}"]

        available = (
            df["feature_ready"]
            & target_price.notna()
            & target_date.notna()
        )

        conditions = []
        labels = []

        for split_name, (start, end) in SPLIT_PERIODS.items():
            start = pd.Timestamp(start)
            end = pd.Timestamp(end)

            condition = (
                available
                & df["date"].between(start, end)
                & target_date.between(start, end)
            )

            conditions.append(condition)
            labels.append(split_name)

        df[f"split_h{horizon}"] = np.select(
            conditions,
            labels,
            default="excluded",
        )

    validate_temporal_splits(df)

    return df


def validate_temporal_splits(
    data: pd.DataFrame,
) -> None:
    for horizon in HORIZONS:
        split_column = f"split_h{horizon}"
        date_column = f"target_date_h{horizon}"
        price_column = f"target_price_h{horizon}"

        for split_name, (start, end) in SPLIT_PERIODS.items():
            start = pd.Timestamp(start)
            end = pd.Timestamp(end)

            subset = data.loc[
                data[split_column] == split_name
            ]

            valid = (
                subset["date"].between(start, end)
                & subset[date_column].between(start, end)
                & subset[price_column].notna()
                & subset["feature_ready"]
                & (subset[date_column] > subset["date"])
            )

            if not valid.all():
                raise ValueError(
                    f"Invalid {split_name} split for "
                    f"H+{horizon}"
                )


def summarize_splits(
    data: pd.DataFrame,
) -> pd.DataFrame:
    records = []

    for horizon in HORIZONS:
        counts = data[
            f"split_h{horizon}"
        ].value_counts()

        record = {
            "horizon": f"H+{horizon}",
            "train": counts.get("train", 0),
            "validation": counts.get("validation", 0),
            "test": counts.get("test", 0),
        }

        record["total"] = (
            record["train"]
            + record["validation"]
            + record["test"]
        )

        records.append(record)

    return pd.DataFrame(records)