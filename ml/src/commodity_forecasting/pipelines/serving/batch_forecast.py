"""Generate and store forecasts from the active MLflow model versions."""

import hashlib
import json
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
from psycopg2.extras import execute_values

from commodity_forecasting.config import GROUP_KEYS, HORIZONS, MARKET_TYPE
from commodity_forecasting.database import connect_database
from commodity_forecasting.models.registry import (
    REGISTRY_MODEL_NAME,
    INPUT_COLUMNS,
    OUTPUT_COLUMNS,
    SEQUENCE_LENGTH,
    prepare_model_input,
    valid_sequence_mask,
)
from commodity_forecasting.pipelines.serving.sync_prices import (
    extract_dimensions,
    stage_observations,
    validate_database,
)
from commodity_forecasting.tracking import configure_tracking


DATASET_PATH = Path("data/processed/modeling_dataset.csv.gz")
POLICY_PATH = Path("models/forecast_policy.json")
POLICY_VERSION = "observed-origin-v1"


def file_sha256(path):
    """Identify the exact dataset snapshot used for inference."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_dataset():
    """Read inference features without loading future target columns."""
    dataset_hash = file_sha256(DATASET_PATH)

    data = pd.read_csv(
        DATASET_PATH,
        usecols=[*INPUT_COLUMNS, "price", "unit", "feature_ready"],
        parse_dates=["date"],
        dtype={
            "reporting_period": "int64",
            "price": "float64",
            "feature_ready": "bool",
        },
        float_precision="round_trip",
    )

    if file_sha256(DATASET_PATH) != dataset_hash:
        raise RuntimeError("Modeling dataset changed during loading.")

    required = [*GROUP_KEYS, "category", "date", "reporting_period"]

    if data.empty or data[required].isna().any().any():
        raise ValueError("Missing dataset identifiers.")

    if data.duplicated([*GROUP_KEYS, "reporting_period"]).any():
        raise ValueError("Duplicate dataset observations.")

    if set(data["market_type"]) != {MARKET_TYPE}:
        raise ValueError("Unexpected market type.")

    prices = data["price"].dropna().to_numpy()

    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("Invalid actual prices.")

    series, calendar = extract_dimensions(data)

    return data, series, calendar, dataset_hash


def prepare_origins(data, origin_period):
    """Require an observed origin price and a valid history window."""
    history = data.loc[
        data["reporting_period"].between(
            origin_period - SEQUENCE_LENGTH + 1,
            origin_period,
        )
    ].sort_values(GROUP_KEYS + ["date"]).reset_index(drop=True)

    history["sequence_ready"] = np.asarray(
        valid_sequence_mask(history, SEQUENCE_LENGTH),
        dtype=bool,
    )

    origins = history.loc[
        history["reporting_period"].eq(origin_period)
    ].copy()

    origins["reason"] = np.select(
        [
            origins["price"].isna(),
            ~origins["feature_ready"],
            ~origins["sequence_ready"],
        ],
        [
            "missing_actual_price",
            "features_not_ready",
            "sequence_not_ready",
        ],
        default=None,
    )

    eligible = origins.loc[origins["reason"].isna()].copy()

    if not eligible["price_t"].eq(eligible["price"]).all():
        raise ValueError("Forecast anchors do not match actual prices.")

    if not eligible["price_is_imputed"].eq(0).all():
        raise ValueError("Imputed origin prices are not allowed.")

    if eligible.empty:
        return origins, eligible, None

    eligible_history = history.merge(
        eligible[GROUP_KEYS],
        on=GROUP_KEYS,
        how="inner",
        validate="many_to_one",
    )

    model_input = prepare_model_input(
        eligible_history,
        origins["date"].iloc[0],
    )

    if len(model_input) != len(eligible) * SEQUENCE_LENGTH:
        raise ValueError("Unexpected model input size.")

    return origins, eligible, model_input


def resolve_models():
    """Resolve aliases once and pin their version numbers."""
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))

    registry = policy["registry"]
    name = registry["name"]

    if (
        name != REGISTRY_MODEL_NAME
        or policy["forecast_horizons"] != HORIZONS
        or policy["horizon_unit"] != "reporting_period"
    ):
        raise ValueError("Forecast policy does not match the model contract.")

    policy_hash = hashlib.sha256(
        json.dumps(policy, sort_keys=True).encode("utf-8")
    ).hexdigest()

    policy_version = f"{POLICY_VERSION}:{policy_hash}"

    client = configure_tracking()

    versions = [
        client.get_model_version_by_alias(
            name,
            registry[f"{role}_alias"],
        )
        for role in ("champion", "challenger")
    ]

    if any(version.status != "READY" for version in versions):
        raise RuntimeError("A registered model version is not ready.")

    champion_version, challenger_version = [
        int(version.version) for version in versions
    ]

    if champion_version == challenger_version:
        raise ValueError("Champion and Challenger must be different versions.")

    # Read the active champion algorithm from the registry.
    champion_algorithm = (
        versions[0].tags or {}
    ).get("algorithm")

    if not champion_algorithm:
        raise ValueError("Champion algorithm metadata is missing.")

    return (
        champion_algorithm,
        name,
        champion_version,
        challenger_version,
        policy_version,
    )


def predict_model(name, version, model_input, eligible, origin_date):
    """Validate model outputs and align them using series identifiers."""
    expected = eligible.set_index(GROUP_KEYS)["price"].sort_index()

    if eligible.empty:
        return pd.DataFrame(
            index=expected.index,
            columns=OUTPUT_COLUMNS,
        )

    print(f"Loading registered model version {version}...")

    model = mlflow.pyfunc.load_model(
        f"models:/{name}/{version}"
    )

    result = model.predict(model_input)

    result["date"] = pd.to_datetime(result["date"])

    if not result["date"].eq(origin_date).all():
        raise ValueError("Unexpected prediction origin date.")

    result = result.set_index(GROUP_KEYS)[OUTPUT_COLUMNS].sort_index()

    if not result.index.equals(expected.index):
        raise ValueError("Prediction series do not match eligible series.")

    values = result.to_numpy(dtype=np.float64)

    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Invalid model predictions.")

    return result


def verify_price_snapshot(cursor, data, series, calendar):
    """Verify that the database contains the same price snapshot."""
    cursor.execute("""
        SELECT series_id, province, commodity, market_type, category, unit
        FROM forecasting.series
    """)

    rows = cursor.fetchall()

    local_series = {
        tuple(None if pd.isna(value) else value for value in row)
        for row in series[
            [*GROUP_KEYS, "category", "unit"]
        ].itertuples(index=False, name=None)
    }

    if {row[1:] for row in rows} != local_series:
        raise ValueError("Database series mismatch. Run sync_prices first.")

    series_map = pd.DataFrame(
        [row[:4] for row in rows],
        columns=["series_id", *GROUP_KEYS],
    )

    cursor.execute("""
        SELECT reporting_period, reporting_date
        FROM forecasting.reporting_calendar
        ORDER BY reporting_period
    """)

    local_calendar = [
        (int(period), date.date())
        for period, date in calendar.itertuples(index=False, name=None)
    ]

    if cursor.fetchall() != local_calendar:
        raise ValueError("Database calendar mismatch. Run sync_prices first.")

    stage_observations(
        cursor,
        data[[*GROUP_KEYS, "reporting_period", "price"]],
        series_map,
    )

    validate_database(cursor, data)

    return {
        tuple(row[1:4]): int(row[0])
        for row in rows
    }


def find_run(cursor, run_key):
    """Check whether this dataset, model pair, and policy were processed."""
    cursor.execute("""
        SELECT run_id
        FROM forecasting.forecast_runs
        WHERE origin_period = %s
          AND dataset_sha256 = %s
          AND registry_name = %s
          AND champion_version = %s
          AND challenger_version = %s
          AND policy_version = %s
    """, run_key)

    row = cursor.fetchone()

    return row[0] if row else None


def validate_run(cursor, run_id, total, eligible_count):
    """Check run metadata, eligibility records, and forecast coverage."""
    cursor.execute("""
        SELECT total_series, eligible_series
        FROM forecasting.forecast_runs
        WHERE run_id = %s
    """, (run_id,))

    if cursor.fetchone() != (total, eligible_count):
        raise RuntimeError("Forecast run metadata mismatch.")

    cursor.execute("""
        SELECT COUNT(*), COUNT(*) FILTER (WHERE eligible)
        FROM forecasting.forecast_series_status
        WHERE run_id = %s
    """, (run_id,))

    if cursor.fetchone() != (total, eligible_count):
        raise RuntimeError("Forecast series coverage mismatch.")

    cursor.execute("""
        SELECT COUNT(*), COUNT(*) FILTER (WHERE NOT s.eligible)
        FROM forecasting.forecast_points p
        JOIN forecasting.forecast_series_status s
          ON p.run_id = s.run_id AND p.series_id = s.series_id
        WHERE p.run_id = %s
    """, (run_id,))

    if cursor.fetchone() != (eligible_count * len(HORIZONS), 0):
        raise RuntimeError("Forecast point coverage mismatch.")


def save_run(cursor, run_key, origins, champion, challenger, series_ids):
    """Store the run and both predictions without overwriting old runs."""
    total = len(origins)
    eligible_count = int(origins["reason"].isna().sum())

    cursor.execute("""
        INSERT INTO forecasting.forecast_runs (
            origin_period, dataset_sha256, registry_name,
            champion_version, challenger_version, policy_version,
            total_series, eligible_series, generated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp())
        ON CONFLICT (
            dataset_sha256, origin_period, registry_name,
            champion_version, challenger_version, policy_version
        ) DO NOTHING
        RETURNING run_id
    """, (*run_key, total, eligible_count))

    row = cursor.fetchone()

    if row is None:
        run_id = find_run(cursor, run_key)
        validate_run(cursor, run_id, total, eligible_count)
        return run_id, False

    run_id = row[0]
    status_rows = []

    for row in origins[
        [*GROUP_KEYS, "price", "reason"]
    ].itertuples(index=False, name=None):
        key = tuple(row[:len(GROUP_KEYS)])
        price, reason = row[-2:]

        status_rows.append((
            run_id,
            series_ids[key],
            None if pd.isna(price) else float(price),
            bool(pd.isna(reason)),
            None if pd.isna(reason) else reason,
        ))

    execute_values(
        cursor,
        """
        INSERT INTO forecasting.forecast_series_status (
            run_id, series_id, origin_price, eligible, reason
        ) VALUES %s
        """,
        status_rows,
        page_size=1000,
    )

    prediction_rows = []

    for key, champion_prices, challenger_prices in zip(
        champion.index,
        champion.to_numpy(),
        challenger.to_numpy(),
    ):
        for index, horizon in enumerate(HORIZONS):
            prediction_rows.append((
                run_id,
                series_ids[key],
                horizon,
                float(champion_prices[index]),
                float(challenger_prices[index]),
            ))

    if prediction_rows:
        execute_values(
            cursor,
            """
            INSERT INTO forecasting.forecast_points (
                run_id, series_id, horizon, champion_price, challenger_price
            ) VALUES %s
            """,
            prediction_rows,
            page_size=1000,
        )

    validate_run(cursor, run_id, total, eligible_count)

    return run_id, True


def main():
    print("Loading modeling dataset...")

    data, series, calendar, dataset_hash = load_dataset()

    origin_period = int(calendar["reporting_period"].iloc[-1])
    origin_date = calendar["date"].iloc[-1]

    origins, eligible, model_input = prepare_origins(
        data,
        origin_period,
    )

    if len(origins) != len(series):
        raise ValueError("Latest reporting period has incomplete series coverage.")

    champion_algorithm, name, champion_version, challenger_version, policy_version = (
        resolve_models()
    )

    run_key = (
        origin_period,
        dataset_hash,
        name,
        champion_version,
        challenger_version,
        policy_version,
    )

    print(f"Origin date: {origin_date.date()}")
    print(f"Champion version: {champion_version}")
    print(f"Challenger version: {challenger_version}")
    print(f"Eligible series: {len(eligible):,} / {len(origins):,}")

    print(
        origins["reason"]
        .fillna("eligible")
        .value_counts()
        .to_string()
    )

    # Skip artifact downloads when this run already exists.
    with connect_database() as connection:
        with connection.cursor() as cursor:
            existing = find_run(cursor, run_key)

            if existing is not None:
                validate_run(cursor, existing, len(origins), len(eligible))

    if existing is not None:
        print(f"NO CHANGES: forecast run {existing} already exists.")
        return

    champion = predict_model(
        name,
        champion_version,
        model_input,
        eligible,
        origin_date,
    )

    challenger = predict_model(
        name,
        challenger_version,
        model_input,
        eligible,
        origin_date,
    )

    if champion_algorithm == "Naive Forecast" and not eligible.empty:
        anchors = (
            eligible.set_index(GROUP_KEYS)["price"]
            .sort_index()
            .to_numpy()
        )

        if not np.array_equal(
            champion.to_numpy(),
            np.repeat(anchors[:, None], len(HORIZONS), axis=1),
        ):
            raise ValueError("Persistence forecast does not match anchor prices.")

    if file_sha256(DATASET_PATH) != dataset_hash:
        raise RuntimeError("Modeling dataset changed during inference.")

    print("Verifying the database price snapshot...")

    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
            )

            series_ids = verify_price_snapshot(
                cursor,
                data,
                series,
                calendar,
            )

            run_id, created = save_run(
                cursor,
                run_key,
                origins,
                champion,
                challenger,
                series_ids,
            )

    print("\nBATCH FORECAST COMPLETED")
    print("=" * 55)
    print(f"Run ID:                 {run_id}")
    print(f"New run created:        {created}")
    print(f"Origin date:            {origin_date.date()}")
    print(f"Origin period:          {origin_period}")
    print(f"Total series:           {len(origins):,}")
    print(f"Eligible series:        {len(eligible):,}")
    print(f"Unavailable series:     {len(origins) - len(eligible):,}")
    print(f"Forecast point rows:    {len(eligible) * len(HORIZONS):,}")
    print("=" * 55)
    print("Batch forecast validation PASSED.")


if __name__ == "__main__":
    main()