# Turn cleaned price histories into the modeling dataset and its companion configuration.
import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from commodity_forecasting.config import (
    GROUP_KEYS,
    HORIZONS,
    CATEGORICAL_FEATURES,
    NUMERICAL_FEATURES,
    FEATURE_COLUMNS,
    METADATA_COLUMNS,
    TARGET_COLUMNS,
    SPLIT_COLUMNS,
    SPLIT_PERIODS,
)

from commodity_forecasting.features.engineering import (
    build_features,
    validate_feature_causality,
)

from commodity_forecasting.features.targets import (
    build_targets,
    assign_temporal_splits,
    summarize_splits,
)

from commodity_forecasting.pipelines.data.prepare_data import (
    compare_csv,
)


logger = logging.getLogger(__name__)


# Build and save features, targets, and split labels, with optional reference checks.
def run_pipeline(
    input_path: Path,
    output_dir: Path,
    verify_against: Path | None = None,
) -> pd.DataFrame:
    logger.info("Loading cleaned data")

    cleaned_data = pd.read_csv(
        input_path,
        parse_dates=["date", "last_observed_date"],
    )

    # Feature engineering
    logger.info("Building features")

    features = build_features(cleaned_data)

    ready_count = int(features["feature_ready"].sum())
    readiness_rate = ready_count / len(features) * 100

    logger.info(
        "Features: %s",
        len(FEATURE_COLUMNS),
    )

    logger.info(
        "Ready observations: %s / %s (%.2f%%)",
        f"{ready_count:,}",
        f"{len(features):,}",
        readiness_rate,
    )

    if verify_against is not None:
        validate_feature_causality(
            cleaned_data,
            features,
            cutoff_date="2025-06-23",
        )

        logger.info("Feature leakage test PASSED")

    # Targets and temporal splits
    logger.info("Building forecasting targets")

    dataset = build_targets(features)
    dataset = assign_temporal_splits(dataset)

    logger.info("Temporal split validation PASSED")

    split_summary = summarize_splits(dataset)

    print("\nTEMPORAL SPLIT SUMMARY")
    print(split_summary.to_string(index=False))

    # Final dataset
    final_columns = (
        METADATA_COLUMNS
        + FEATURE_COLUMNS
        + TARGET_COLUMNS
        + SPLIT_COLUMNS
    )

    dataset = dataset[final_columns]

    # Keep every observation for inference, including rows without supervised labels.
    if len(dataset) != len(cleaned_data):
        raise ValueError(
            "Observation count changed during processing"
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    dataset_path = output_dir / "modeling_dataset.csv.gz"

    dataset.to_csv(
        dataset_path,
        index=False,
        compression="gzip",
    )

    # Save the feature order and split dates so training can interpret the dataset.
    config = {
        "group_keys": GROUP_KEYS,
        "horizons": HORIZONS,
        "categorical_features": CATEGORICAL_FEATURES,
        "numerical_features": NUMERICAL_FEATURES,
        "feature_columns": FEATURE_COLUMNS,
        "split_periods": SPLIT_PERIODS,
    }

    config_path = output_dir / "modeling_config.json"

    with config_path.open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(config, file, indent=4)

    logger.info("Final dataset shape: %s", dataset.shape)
    logger.info("Dataset saved to %s", dataset_path)
    logger.info("Configuration saved to %s", config_path)

    # Compare against notebook outputs
    if verify_against is not None:
        logger.info("Verifying notebook parity")

        compare_csv(
            dataset_path,
            verify_against / "modeling_dataset.csv.gz",
        )

        with (
            verify_against / "modeling_config.json"
        ).open("r", encoding="utf-8") as file:
            reference_config = json.load(file)

        if config != reference_config:
            raise AssertionError(
                "Modeling configuration mismatch"
            )

        logger.info("Notebook parity PASSED")

    logger.info("Dataset building completed")

    return dataset


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Build forecasting dataset"
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/processed/cleaned_prices.csv.gz"),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed"),
    )

    parser.add_argument(
        "--verify-against",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    run_pipeline(
        input_path=args.input,
        output_dir=args.output_dir,
        verify_against=args.verify_against,
    )


if __name__ == "__main__":
    main()