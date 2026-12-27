"""Synchronize historical price observations with the application database."""

import argparse
import io
from pathlib import Path

import numpy as np
import pandas as pd
from psycopg2.extras import execute_values

from commodity_forecasting.config import (
    COMMODITY_CATEGORIES,
    GROUP_KEYS,
    HISTORICAL_START_DATE,
    HISTORICAL_END_DATE,
    MARKET_TYPE,
)
from commodity_forecasting.database import connect_database


INPUT_COLUMNS = [
    *GROUP_KEYS,
    "category",
    "unit",
    "date",
    "reporting_period",
    "price",
]

EXPECTED_SERIES = 696


def load_dataset(input_path):
    """Load and validate the cleaned price dataset."""
    data = pd.read_csv(
        input_path,
        usecols=INPUT_COLUMNS,
        dtype={"reporting_period": "int64", "price": "float64"},
        float_precision="round_trip",
    )

    data["date"] = pd.to_datetime(data["date"], errors="raise")

    required = [
        *GROUP_KEYS,
        "category",
        "date",
        "reporting_period",
    ]

    if data.empty or data[required].isna().any().any():
        raise ValueError("Dataset is empty or contains missing identifiers.")

    if data.duplicated([*GROUP_KEYS, "reporting_period"]).any():
        raise ValueError("Duplicate price observations detected.")

    if set(data["market_type"]) != {MARKET_TYPE}:
        raise ValueError("Unexpected market type.")

    if set(data["commodity"]) != set(COMMODITY_CATEGORIES):
        raise ValueError("Commodity coverage does not match configuration.")

    if not data["unit"].dropna().isin(["kg", "liter"]).all():
        raise ValueError("Unexpected price unit.")

    actual_prices = data["price"].dropna().to_numpy()

    if not np.isfinite(actual_prices).all() or (actual_prices <= 0).any():
        raise ValueError("Invalid observed prices.")

    return data


def extract_dimensions(data):
    """Extract unique forecasting series and reporting dates."""
    series = (
        data[[*GROUP_KEYS, "category", "unit"]]
        .drop_duplicates()
        .sort_values(GROUP_KEYS)
        .reset_index(drop=True)
    )

    if series.duplicated(GROUP_KEYS).any():
        raise ValueError("Inconsistent metadata within a forecasting series.")

    if len(series) != EXPECTED_SERIES:
        raise ValueError(
            f"Expected {EXPECTED_SERIES} series, found {len(series)}."
        )

    expected_categories = series["commodity"].map(COMMODITY_CATEGORIES)

    if not series["category"].eq(expected_categories).all():
        raise ValueError("Commodity category mismatch.")

    calendar = (
        data[["reporting_period", "date"]]
        .drop_duplicates()
        .sort_values("reporting_period")
        .reset_index(drop=True)
    )

    if calendar["reporting_period"].tolist() != list(range(len(calendar))):
        raise ValueError("Reporting periods must be contiguous.")

    if (
        calendar["date"].duplicated().any()
        or not calendar["date"].is_monotonic_increasing
    ):
        raise ValueError("Invalid reporting calendar.")

    if not calendar["date"].eq(calendar["date"].dt.normalize()).all():
        raise ValueError("Reporting dates must not contain time values.")

    if calendar["date"].iloc[0] != pd.Timestamp(HISTORICAL_START_DATE):
        raise ValueError("Historical start date has changed.")

    if not calendar["date"].eq(pd.Timestamp(HISTORICAL_END_DATE)).any():
        raise ValueError("Historical benchmark end date is missing.")

    if len(data) != len(series) * len(calendar):
        raise ValueError("Incomplete series and reporting period grid.")

    return series, calendar


def sync_series(cursor, series):
    """Insert series metadata and retrieve database identifiers."""
    columns = [*GROUP_KEYS, "category", "unit"]

    local_rows = [
        tuple(None if pd.isna(value) else value for value in row)
        for row in series[columns].itertuples(index=False, name=None)
    ]

    cursor.execute("""
        SELECT
            series_id,
            province,
            commodity,
            market_type,
            category,
            unit
        FROM forecasting.series
    """)

    existing = cursor.fetchall()

    if not existing:
        execute_values(
            cursor,
            """
            INSERT INTO forecasting.series (
                province, commodity, market_type, category, unit
            )
            VALUES %s
            """,
            local_rows,
            page_size=1000,
        )

        cursor.execute("""
            SELECT
                series_id,
                province,
                commodity,
                market_type,
                category,
                unit
            FROM forecasting.series
        """)

        existing = cursor.fetchall()

    if {row[1:] for row in existing} != set(local_rows):
        raise ValueError("Local and database series metadata do not match.")

    return pd.DataFrame(
        [row[:4] for row in existing],
        columns=["series_id", *GROUP_KEYS],
    )


def sync_calendar(cursor, calendar):
    """Append new reporting dates without modifying historical periods."""
    local_rows = [
        (int(period), date.date())
        for period, date in calendar.itertuples(index=False, name=None)
    ]

    cursor.execute("""
        SELECT reporting_period, reporting_date
        FROM forecasting.reporting_calendar
        ORDER BY reporting_period
    """)

    existing = cursor.fetchall()

    if existing != local_rows[:len(existing)]:
        raise ValueError("Existing reporting calendar has changed.")

    new_rows = local_rows[len(existing):]

    if new_rows:
        execute_values(
            cursor,
            """
            INSERT INTO forecasting.reporting_calendar (
                reporting_period, reporting_date
            )
            VALUES %s
            """,
            new_rows,
            page_size=1000,
        )


def stage_observations(cursor, data, series_map):
    """Bulk load observations into a temporary staging table."""
    observations = data.merge(
        series_map,
        on=GROUP_KEYS,
        how="left",
        validate="many_to_one",
    )

    if observations["series_id"].isna().any():
        raise ValueError("Unable to resolve forecasting series IDs.")

    observations["series_id"] = observations["series_id"].astype(int)

    observations = observations[
        ["series_id", "reporting_period", "price"]
    ].sort_values(["series_id", "reporting_period"])

    cursor.execute("""
        CREATE TEMP TABLE price_sync_stage (
            series_id INTEGER NOT NULL,
            reporting_period INTEGER NOT NULL,
            price DOUBLE PRECISION,
            PRIMARY KEY (series_id, reporting_period)
        ) ON COMMIT DROP
    """)

    buffer = io.StringIO()

    observations.to_csv(
        buffer,
        index=False,
        header=False,
        na_rep="",
        float_format="%.17g",
    )

    buffer.seek(0)

    cursor.copy_expert(
        """
        COPY pg_temp.price_sync_stage (
            series_id, reporting_period, price
        )
        FROM STDIN WITH (FORMAT CSV, NULL '')
        """,
        buffer,
    )

    cursor.execute("ANALYZE pg_temp.price_sync_stage")


def merge_observations(cursor):
    """Insert new observations and apply actual price revisions."""
    cursor.execute("""
        SELECT
            COUNT(*) FILTER (
                WHERE p.series_id IS NULL
            ),
            COUNT(*) FILTER (
                WHERE p.series_id IS NOT NULL
                  AND p.price IS NULL
                  AND s.price IS NOT NULL
            ),
            COUNT(*) FILTER (
                WHERE p.price IS NOT NULL
                  AND s.price IS NOT NULL
                  AND p.price IS DISTINCT FROM s.price
            ),
            COUNT(*) FILTER (
                WHERE p.price IS NOT NULL
                  AND s.price IS NULL
            )
        FROM pg_temp.price_sync_stage s
        LEFT JOIN forecasting.price_observations p
            ON p.series_id = s.series_id
            AND p.reporting_period = s.reporting_period
    """)

    inserted, filled, revised, regressions = cursor.fetchone()

    if regressions:
        raise ValueError(
            f"Synchronization would remove {regressions} observed prices."
        )

    cursor.execute("""
        INSERT INTO forecasting.price_observations AS existing (
            series_id,
            reporting_period,
            price,
            first_observed_at,
            updated_at
        )
        SELECT
            s.series_id,
            s.reporting_period,
            s.price,
            CASE
                WHEN s.price IS NOT NULL THEN CURRENT_TIMESTAMP
                ELSE NULL
            END,
            CURRENT_TIMESTAMP
        FROM pg_temp.price_sync_stage s
        LEFT JOIN forecasting.price_observations p
            ON p.series_id = s.series_id
            AND p.reporting_period = s.reporting_period
        WHERE p.series_id IS NULL
           OR (
                s.price IS NOT NULL
                AND p.price IS DISTINCT FROM s.price
           )
        ON CONFLICT (series_id, reporting_period)
        DO UPDATE SET
            price = EXCLUDED.price,
            first_observed_at = COALESCE(
                existing.first_observed_at,
                EXCLUDED.first_observed_at
            ),
            updated_at = EXCLUDED.updated_at
        WHERE EXCLUDED.price IS NOT NULL
          AND existing.price IS DISTINCT FROM EXCLUDED.price
    """)

    affected = cursor.rowcount

    if affected != inserted + filled + revised:
        raise RuntimeError("Unexpected number of affected observations.")

    return inserted, filled, revised


def validate_database(cursor, data):
    """Verify database counts and observation values against the dataset."""
    cursor.execute("""
        SELECT COUNT(*), COUNT(price)
        FROM forecasting.price_observations
    """)

    total_rows, observed_prices = cursor.fetchone()

    if total_rows != len(data):
        raise RuntimeError("Database row count does not match the dataset.")

    if observed_prices != int(data["price"].notna().sum()):
        raise RuntimeError("Observed price count does not match.")

    cursor.execute("""
        SELECT COUNT(*)
        FROM pg_temp.price_sync_stage s
        LEFT JOIN forecasting.price_observations p
            ON p.series_id = s.series_id
            AND p.reporting_period = s.reporting_period
        WHERE p.series_id IS NULL
           OR p.price IS DISTINCT FROM s.price
    """)

    mismatched_rows = cursor.fetchone()[0]

    if mismatched_rows:
        raise RuntimeError(
            f"Database validation found {mismatched_rows} mismatches."
        )

    return total_rows, observed_prices


def sync_prices(input_path):
    """Synchronize the canonical dataset in a single transaction."""
    print("Loading cleaned dataset...")

    data = load_dataset(input_path)
    series, calendar = extract_dimensions(data)

    print(f"Series: {len(series):,}")
    print(f"Reporting periods: {len(calendar):,}")
    print(f"Source observations: {len(data):,}")

    with connect_database() as connection:
        with connection.cursor() as cursor:
            print("Synchronizing series metadata...")
            series_map = sync_series(cursor, series)

            print("Synchronizing reporting calendar...")
            sync_calendar(cursor, calendar)

            print("Bulk loading observations...")
            stage_observations(cursor, data, series_map)

            print("Applying observation changes...")
            inserted, filled, revised = merge_observations(cursor)

            print("Validating synchronized data...")
            total_rows, observed_prices = validate_database(cursor, data)

    affected_rows = inserted + filled + revised

    print("\nPRICE SYNCHRONIZATION COMPLETED")
    print("=" * 55)
    print(f"Series:                 {len(series):,}")
    print(f"Reporting periods:      {len(calendar):,}")
    print(f"Total observations:     {total_rows:,}")
    print(f"Observed prices:         {observed_prices:,}")
    print(f"Missing prices:          {total_rows - observed_prices:,}")
    print(f"Inserted rows:           {inserted:,}")
    print(f"Filled missing prices:   {filled:,}")
    print(f"Revised prices:          {revised:,}")
    print(f"Affected rows:           {affected_rows:,}")
    print(f"Unchanged rows:          {total_rows - affected_rows:,}")
    print(f"Latest reporting date:   {calendar['date'].max().date()}")
    print("=" * 55)
    print("Database synchronization validation PASSED.")


def main():
    parser = argparse.ArgumentParser(
        description="Synchronize historical commodity prices."
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/processed/cleaned_prices.csv.gz"),
    )

    args = parser.parse_args()
    sync_prices(args.input)


if __name__ == "__main__":
    main()