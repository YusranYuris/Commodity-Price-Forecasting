# Decide whether newly observed data warrants model retraining.

from datetime import date

from commodity_forecasting.config import HISTORICAL_END_DATE
from commodity_forecasting.database import connect_database
from commodity_forecasting.tracking import configure_tracking
from commodity_forecasting.models.registry import REGISTRY_MODEL_NAME

from commodity_forecasting.pipelines.monitoring.monitor_data import (
    load_recent_prices,
    summarize_data,
    MIN_COVERAGE_PCT,
)
import argparse
import json
import logging
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from commodity_forecasting.config import GROUP_KEYS, HORIZONS
from commodity_forecasting.models.bilstm import valid_sequence_mask
from commodity_forecasting.models.training import TrainingConfig

from commodity_forecasting.pipelines.serving.batch_forecast import (
    DATASET_PATH,
    file_sha256,
    verify_price_snapshot,
)

from commodity_forecasting.pipelines.serving.sync_prices import extract_dimensions
from commodity_forecasting.pipelines.training.train_model import run_pipeline
from commodity_forecasting.pipelines.registry.register_models import register_candidate

MIN_NEW_PERIODS = 30
PERIODIC_RETRAIN_PERIODS = 60
DRIFT_THRESHOLD = 0.25

VALIDATION_PERIODS = 20

RETRAINING_DIR = Path("data/processed/retraining")


# Find the latest successfully registered retraining snapshot.
def get_last_retraining_date():
    client = configure_tracking()

    versions = client.search_model_versions(
        f"name = '{REGISTRY_MODEL_NAME}'"
    )

    dates = [date.fromisoformat(HISTORICAL_END_DATE)]

    for version in versions:
        tags = version.tags or {}

        if (
            version.status == "READY"
            and tags.get("inference_validation") == "passed"
            and "retraining_data_end" in tags
        ):
            dates.append(
                date.fromisoformat(tags["retraining_data_end"])
            )

    return max(dates)


# Count new reporting periods and periods with sufficient coverage.
def count_new_periods(previous_date, latest_date):
    query = """
        WITH period_coverage AS (
            SELECT
                c.reporting_date,
                100.0 * COUNT(o.price)
                / NULLIF(
                    (SELECT COUNT(*) FROM forecasting.series),
                    0
                ) AS coverage_pct

            FROM forecasting.reporting_calendar c

            LEFT JOIN forecasting.price_observations o
                ON o.reporting_period = c.reporting_period

            WHERE c.reporting_date > %s
                AND c.reporting_date <= %s

            GROUP BY c.reporting_date
        )

        SELECT
            COUNT(*),
            COUNT(*) FILTER (
                WHERE coverage_pct >= %s
            )
        FROM period_coverage
    """

    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")

            cursor.execute(
                query,
                (
                    previous_date,
                    latest_date,
                    MIN_COVERAGE_PCT,
                ),
            )

            return cursor.fetchone()


# Keep the decision independent from database and MLflow operations.
def decide_retraining(quality_ok, new_complete_periods, psi):
    if not quality_ok:
        return False, "Recent data coverage is insufficient."

    if new_complete_periods < MIN_NEW_PERIODS:
        return False, "Insufficient new reporting periods."

    if psi is not None and psi >= DRIFT_THRESHOLD:
        return True, "Significant price distribution shift."

    if new_complete_periods >= PERIODIC_RETRAIN_PERIODS:
        return True, "Periodic retraining is due."

    return False, "No retraining trigger detected."


# Gather the monitoring evidence used for the decision.
def get_retraining_state():
    report = summarize_data(load_recent_prices())

    latest = report["coverage"].iloc[-1]
    latest_date = date.fromisoformat(
        str(latest["reporting_date"])
    )

    previous_date = get_last_retraining_date()

    new_periods, complete_periods = count_new_periods(
        previous_date,
        latest_date,
    )

    should_retrain, reason = decide_retraining(
        quality_ok=report["quality_ok"],
        new_complete_periods=complete_periods,
        psi=report["psi"],
    )

    return {
        "previous_data_end": previous_date,
        "latest_data_end": latest_date,
        "latest_coverage": float(latest["coverage_pct"]),
        "new_periods": new_periods,
        "complete_periods": complete_periods,
        "psi": report["psi"],
        "should_retrain": should_retrain,
        "reason": reason,
    }

# Build an expanding training split without modifying the original dataset.
def build_retraining_split(
    data: pd.DataFrame,
    validation_periods: int = VALIDATION_PERIODS,
    sequence_length: int = 20,
):
    df = data.sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True).copy()

    df["date"] = pd.to_datetime(df["date"])

    dates = pd.DatetimeIndex(
        df["date"].drop_duplicates()
    ).sort_values()

    minimum_periods = (
        validation_periods + sequence_length + max(HORIZONS)
    )

    if (
        validation_periods <= max(HORIZONS)
        or len(dates) < minimum_periods
    ):
        raise ValueError("Insufficient history for retraining.")

    split_periods = {
        "train": [
            dates[0].strftime("%Y-%m-%d"),
            dates[-validation_periods - 1].strftime("%Y-%m-%d"),
        ],
        "validation": [
            dates[-validation_periods].strftime("%Y-%m-%d"),
            dates[-1].strftime("%Y-%m-%d"),
        ],
    }

    sequence_ready = valid_sequence_mask(df, sequence_length)

    feature_ready = (
        df["feature_ready"].eq(True)
        & sequence_ready
        & df["price_t"].gt(0)
        & np.isfinite(df["price_t"])
    )

    for horizon in HORIZONS:
        target_date = pd.to_datetime(
            df[f"target_date_h{horizon}"]
        )

        target_price = df[f"target_price_h{horizon}"]

        available = (
            feature_ready
            & target_date.gt(df["date"])
            & target_price.gt(0)
            & np.isfinite(target_price)
        )

        split_column = f"split_h{horizon}"
        df[split_column] = "excluded"

        for name, period in split_periods.items():
            start, end = map(pd.Timestamp, period)

            mask = (
                available
                & df["date"].between(start, end)
                & target_date.between(start, end)
            )

            df.loc[mask, split_column] = name

            if not mask.any():
                raise ValueError(
                    f"Empty {name} split for H+{horizon}"
                )

    return df, split_periods

# Display the candidate's training and validation coverage.
def print_split_summary(data, split_periods):
    print("\nRETRAINING SPLIT")
    print("=" * 60)

    for name, period in split_periods.items():
        print(f"{name.title()}: {period[0]} to {period[1]}")

    records = []

    for horizon in HORIZONS:
        counts = data[f"split_h{horizon}"].value_counts()

        records.append({
            "horizon": f"H+{horizon}",
            "train": counts.get("train", 0),
            "validation": counts.get("validation", 0),
        })

    print()
    print(pd.DataFrame(records).to_string(index=False))


# Prepare an isolated dataset and register a newly trained candidate.
def execute_retraining(state, device="auto", preview=False):
    if not preview and not state["should_retrain"]:
        print("\nSKIP RETRAINING")
        return

    source_hash = file_sha256(DATASET_PATH)

    data = pd.read_csv(
        DATASET_PATH,
        parse_dates=["date", "last_observed_date"],
        float_precision="round_trip",
        low_memory=False,
    )

    if file_sha256(DATASET_PATH) != source_hash:
        raise RuntimeError("Source dataset changed during loading.")

    latest_date = data["date"].max().date()

    if latest_date != state["latest_data_end"]:
        raise ValueError(
            "Dataset and database dates do not match."
        )

    config = TrainingConfig()

    dataset, split_periods = build_retraining_split(
        data,
        sequence_length=config.sequence_length,
    )

    print_split_summary(dataset, split_periods)

    if preview:
        print("\nPREVIEW COMPLETED. No files or models changed.")
        return

    # Verify that training uses the synchronized price snapshot.
    series, calendar = extract_dimensions(data)

    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
            )

            verify_price_snapshot(
                cursor,
                data,
                series,
                calendar,
            )

    snapshot_dir = RETRAINING_DIR / (
        f"{latest_date}-{source_hash[:12]}"
    )

    snapshot_dir.mkdir(parents=True, exist_ok=False)

    input_path = snapshot_dir / "modeling_dataset.csv.gz"
    candidate_dir = snapshot_dir / "candidate"

    dataset.to_csv(
        input_path,
        index=False,
        compression="gzip",
    )

    source_config = json.loads(
        DATASET_PATH.with_name("modeling_config.json")
        .read_text(encoding="utf-8")
    )

    source_config["split_periods"] = split_periods

    (snapshot_dir / "modeling_config.json").write_text(
        json.dumps(source_config, indent=4),
        encoding="utf-8",
    )

    # Preserve the DVC references used for this training run.
    lineage_dir = snapshot_dir / "lineage"
    lineage_dir.mkdir()

    for path in [
        Path("data/raw.dvc"),
        Path("dvc.yaml"),
        Path("dvc.lock"),
    ]:
        shutil.copy2(path, lineage_dir / path.name)

    # Reuse the existing BiLSTM training pipeline.
    run_pipeline(
        input_path=input_path,
        output_dir=candidate_dir,
        config=config,
        device_name=device,
    )

    metadata_path = candidate_dir / "training_run.json"

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    metadata["retraining"] = {
        "retraining_data_end": latest_date.isoformat(),
        "source_dataset_sha256": source_hash,
        "validation_periods": VALIDATION_PERIODS,
        "trigger": state["reason"],
    }

    metadata_path.write_text(
        json.dumps(metadata, indent=4),
        encoding="utf-8",
    )

    register_candidate(
        candidate_dir=candidate_dir,
        input_path=input_path,
    )

    print("\nRETRAINING COMPLETED")

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Evaluate and execute model retraining"
    )

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--apply", action="store_true")

    parser.add_argument(
        "--device",
        choices=["auto", "cpu", "cuda"],
        default="auto",
    )

    args = parser.parse_args()

    state = get_retraining_state()

    print("\nRETRAINING DECISION")
    print("=" * 60)

    for key, value in state.items():
        print(f"{key}: {value}")

    if args.preview or args.apply:
        execute_retraining(
            state,
            device=args.device,
            preview=args.preview,
        )
    else:
        print(
            "\nRETRAIN"
            if state["should_retrain"]
            else "\nSKIP RETRAINING"
        )


if __name__ == "__main__":
    main()