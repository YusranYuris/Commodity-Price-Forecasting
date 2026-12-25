# Train the BiLSTM and save its checkpoint, preprocessor, and run metadata.
import argparse
import json
import logging
import time

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
import torch

from commodity_forecasting.config import (
    FEATURE_COLUMNS,
    HORIZONS,
)

from commodity_forecasting.models.bilstm import (
    BiLSTMForecaster,
)

from commodity_forecasting.models.training import (
    TrainingConfig,
    train_bilstm,
)


logger = logging.getLogger(__name__)


def resolve_device(device_name: str) -> torch.device:
    if device_name == "auto":
        device_name = (
            "cuda" if torch.cuda.is_available() else "cpu"
        )

    if device_name == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available")

    return torch.device(device_name)


# Train a candidate from the prepared dataset and verify the saved checkpoint can load.
def run_pipeline(
    input_path: Path,
    output_dir: Path,
    config: TrainingConfig,
    device_name: str = "auto",
) -> None:
    # Require an empty output directory to avoid overwriting or mixing training runs.
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(
            f"Output directory is not empty: {output_dir}"
        )

    started_at = time.perf_counter()

    device = resolve_device(device_name)

    logger.info("Training device: %s", device)

    # Load dataset configuration
    config_path = (
        input_path.parent / "modeling_config.json"
    )

    with config_path.open(
        "r", encoding="utf-8"
    ) as file:
        dataset_config = json.load(file)

    if dataset_config["feature_columns"] != FEATURE_COLUMNS:
        raise ValueError("Feature configuration mismatch")

    if dataset_config["horizons"] != HORIZONS:
        raise ValueError("Forecast horizon mismatch")

    split_periods = dataset_config["split_periods"]

    logger.info("Loading modeling dataset")

    data = pd.read_csv(
        input_path,
        parse_dates=["date", "last_observed_date"],
        low_memory=False,
    )

    # Train BiLSTM candidate
    checkpoint, preprocessor, history, summary = train_bilstm(
        data=data,
        split_periods=split_periods,
        config=config,
        device=device,
    )

    duration = time.perf_counter() - started_at

    # Save candidate artifacts
    output_dir.mkdir(parents=True, exist_ok=True)

    model_path = output_dir / "bilstm.pt"

    preprocessor_path = (
        output_dir / "dl_preprocessor.joblib"
    )

    torch.save(checkpoint, model_path)

    joblib.dump(
        preprocessor,
        preprocessor_path,
    )

    history.to_csv(
        output_dir / "training_history.csv",
        index=False,
    )

    run_metadata = {
        "model": "BiLSTM",
        "status": "candidate",
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "dataset_path": str(input_path),
        "device": str(device),
        "training_time_seconds": duration,
        "parameters": asdict(config),
        "split_periods": split_periods,
        "metrics": summary,
    }

    with (
        output_dir / "training_run.json"
    ).open("w", encoding="utf-8") as file:
        json.dump(
            run_metadata,
            file,
            indent=4,
        )

    # Verify saved checkpoint
    saved_checkpoint = torch.load(
        model_path,
        map_location="cpu",
        weights_only=True,
    )

    restored_model = BiLSTMForecaster(
        input_size=saved_checkpoint["input_size"],
        category_sizes=saved_checkpoint["category_sizes"],
        hidden_size=saved_checkpoint["hidden_size"],
        n_horizons=len(saved_checkpoint["horizons"]),
    )

    restored_model.load_state_dict(
        saved_checkpoint["state_dict"]
    )

    logger.info("Checkpoint loading validation PASSED")

    print("\nTRAINING SUMMARY")
    print(f"Model: BiLSTM")
    print(f"Status: Candidate")
    print(f"Best epoch: {summary['best_epoch']}")
    print(
        "Best validation MAE: "
        f"{summary['best_validation_mae']:,.3f}"
    )
    print(f"Training duration: {duration:.2f} seconds")

    print("\nVALIDATION MAE BY HORIZON")

    for horizon, mae in summary[
        "validation_mae_by_horizon"
    ].items():
        print(f"{horizon}: {mae:,.3f}")

    logger.info("Candidate artifacts saved to %s", output_dir)
    logger.info("Training pipeline completed")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Train BiLSTM forecasting model"
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=Path(
            "data/processed/modeling_dataset.csv.gz"
        ),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--epochs",
        type=int,
        default=12,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=512,
    )

    parser.add_argument(
        "--device",
        choices=["auto", "cuda", "cpu"],
        default="auto",
    )

    args = parser.parse_args()

    if args.epochs < 1 or args.batch_size < 1:
        parser.error("Epochs and batch size must be positive")

    config = TrainingConfig(
        epochs=args.epochs,
        batch_size=args.batch_size,
    )

    run_pipeline(
        input_path=args.input,
        output_dir=args.output_dir,
        config=config,
        device_name=args.device,
    )


if __name__ == "__main__":
    main()