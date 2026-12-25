# Read, validate, and clean the historical commodity price workbooks.
from pathlib import Path
from datetime import datetime, date

import numpy as np
import pandas as pd
import pandera.pandas as pa

from commodity_forecasting.config import (
    COMMODITY_CATEGORIES,
    MARKET_TYPE,
    GROUP_KEYS,
    KEY_COLUMNS,
    MAX_FFILL_PERIODS,
    ANOMALY_THRESHOLD
)


# Convert one commodity workbook into a row per province and reporting date.
def transform_file(path: Path) -> pd.DataFrame:

    raw = pd.read_excel(
        path,
        engine="openpyxl",
        dtype=object,
        keep_default_na=False
    )

    required_columns = {"No", "Komoditas (Rp)"}

    if not required_columns.issubset(raw.columns):
        raise ValueError(f"Invalid schema: {path.name}")

    wide = (
        raw.drop(columns="No")
        .rename(columns={"Komoditas (Rp)": "province"})
    )

    wide["province"] = (
        wide["province"].astype(str).str.strip()
    )

    # Normalize both Excel dates and text headers before reshaping the sheet.
    dates = [
        pd.Timestamp(col)
        if isinstance(col, (datetime, date))
        else pd.to_datetime(
            str(col).replace(" ", ""),
            format="%d/%m/%Y"
        )
        for col in wide.columns[1:]
    ]

    if len(dates) != len(set(dates)):
        raise ValueError(f"Duplicate dates: {path.name}")

    wide.columns = ["province", *dates]

    long = wide.melt(
        id_vars="province",
        var_name="date",
        value_name="price"
    )

    long["date"] = pd.to_datetime(long["date"])

    # Treat blanks and dashes as missing and reject malformed price values.
    prices = (
        long["price"]
        .astype("string")
        .str.strip()
        .replace(["", "-", "–", "—"], pd.NA)
    )

    valid_pattern = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"

    invalid = (
        prices.notna()
        & ~prices.str.fullmatch(valid_pattern, na=False)
    )

    if invalid.any():
        raise ValueError(
            f"Invalid prices in {path.name}"
        )

    long["price"] = pd.to_numeric(
        prices.str.replace(",", "", regex=False),
        errors="raise"
    ).astype(float)

    long["commodity"] = path.stem
    long["category"] = COMMODITY_CATEGORIES[path.stem]
    long["market_type"] = MARKET_TYPE

    long["unit"] = (
        None
        if long["category"].iloc[0] == "minyak_goreng"
        else "kg"
    )

    long["source_file"] = path.name

    return long[
        [
            "date",
            "province",
            "commodity",
            "category",
            "market_type",
            "unit",
            "price",
            "source_file"
        ]
    ]


# Check the workbook inventory and combine the provincial and national price records.
def load_raw_directory(
    raw_dir: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:

    files = sorted(
        p for p in raw_dir.glob("*.xlsx")
        if not p.name.startswith("~$")
    )

    expected = {
        f"{name}.xlsx"
        for name in COMMODITY_CATEGORIES
    }

    available = {p.name for p in files}

    if expected != available:
        raise ValueError(
            f"Missing files: {expected - available}\n"
            f"Unexpected files: {available - expected}"
        )

    combined = pd.concat(
        [transform_file(path) for path in files],
        ignore_index=True
    )

    # Keep the all-province aggregate separate from the provincial series.
    national_mask = (
        combined["province"]
        .str.casefold()
        .eq("semua provinsi")
    )

    provincial = (
        combined.loc[~national_mask]
        .sort_values(KEY_COLUMNS)
        .reset_index(drop=True)
    )

    national = combined.loc[national_mask].copy()

    return provincial, national


# Check the price schema, date boundaries, and coverage across all series.
def validate_prices(
    data: pd.DataFrame,
    start_date=None,
    end_date=None
) -> None:

    schema = pa.DataFrameSchema(
        {
            "date": pa.Column(pa.DateTime),
            "province": pa.Column(str),
            "commodity": pa.Column(str),
            "category": pa.Column(str),
            "market_type": pa.Column(
                str,
                checks=pa.Check.isin([MARKET_TYPE])
            ),
            "unit": pa.Column(
                str,
                checks=pa.Check.isin(["kg", "liter"]),
                nullable=True
            ),
            "price": pa.Column(
                float,
                checks=pa.Check.gt(0),
                nullable=True
            ),
            "source_file": pa.Column(str)
        },
        unique=KEY_COLUMNS,
        strict=True
    )

    if data.empty:
        raise ValueError("Empty dataset.")

    schema.validate(data, lazy=True)

    if start_date is not None:
        if data["date"].min() != pd.Timestamp(start_date):
            raise ValueError("Unexpected start date.")

    if end_date is not None:
        if data["date"].max() != pd.Timestamp(end_date):
            raise ValueError("Unexpected end date.")

    if set(data["commodity"]) != set(COMMODITY_CATEGORIES):
        raise ValueError("Incomplete commodity coverage.")

    # Require a row for every reporting date in each series, even if the price is missing.
    complete_periods = (
        data.groupby(GROUP_KEYS)["date"]
        .nunique()
        .eq(data["date"].nunique())
        .all()
    )

    if not complete_periods:
        raise ValueError("Incomplete reporting periods.")


# Preserve reported prices and fill only short gaps in the history used for features.
def clean_prices(data: pd.DataFrame) -> pd.DataFrame:

    df = (
        data.copy()
        .sort_values(KEY_COLUMNS)
        .reset_index(drop=True)
    )

    original_prices = df["price"].copy()

    # Carry prices forward within each series so fills use only earlier observations.
    df["price_history"] = (
        df.groupby(GROUP_KEYS, sort=False)["price"]
        .ffill(limit=MAX_FFILL_PERIODS)
    )

    df["price_is_imputed"] = (
        df["price"].isna()
        & df["price_history"].notna()
    )

    df["history_status"] = np.select(
        [
            df["price"].notna(),
            df["price_is_imputed"]
        ],
        [
            "observed",
            "forward_filled"
        ],
        default="unavailable"
    )

    # Measure the age of a price in reporting periods so calendar gaps do not inflate it.
    date_to_period = {
        d: i
        for i, d in enumerate(
            sorted(df["date"].unique())
        )
    }

    df["reporting_period"] = (
        df["date"].map(date_to_period)
    )

    df["last_observed_date"] = (
        df["date"].where(df["price"].notna())
    )

    df["last_observed_date"] = (
        df.groupby(GROUP_KEYS)["last_observed_date"]
        .ffill()
    )

    df["periods_since_observed"] = (
        df["reporting_period"]
        - df["last_observed_date"].map(date_to_period)
    ).astype("Int64")

    # Flag abrupt changes only between actual prices in consecutive reporting periods.
    grouped = df.groupby(GROUP_KEYS, sort=False)

    previous_price = grouped["price"].shift(1)
    previous_period = grouped["reporting_period"].shift(1)

    valid_comparison = (
        df["price"].notna()
        & previous_price.notna()
        & (df["reporting_period"] - previous_period == 1)
    )

    df["actual_price_change_pct"] = (
        (df["price"] - previous_price)
        / previous_price * 100
    ).where(valid_comparison)

    df["potential_anomaly"] = (
        df["actual_price_change_pct"]
        .abs()
        .ge(ANOMALY_THRESHOLD)
        .astype("boolean")
        .where(valid_comparison)
    )

    if not df["price"].equals(original_prices):
        raise ValueError("Original prices were modified.")

    observed = df["price"].notna()

    if not df.loc[observed, "price"].equals(
        df.loc[observed, "price_history"]
    ):
        raise ValueError("Observed prices were modified.")

    if not df.loc[
        df["price_is_imputed"],
        "periods_since_observed"
    ].between(1, MAX_FFILL_PERIODS).all():

        raise ValueError("Invalid forward-fill duration.")

    return df