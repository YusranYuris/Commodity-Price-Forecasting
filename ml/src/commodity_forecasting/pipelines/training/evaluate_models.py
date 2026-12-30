# Compare the champion and challenger on held-out data and export the latest forecasts.
import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from commodity_forecasting.config import (
    GROUP_KEYS,
    HORIZONS,
    SPLIT_PERIODS,
)

from commodity_forecasting.models.forecasting import (
    predict,
    format_forecasts,
)


logger = logging.getLogger(__name__)


def calculate_metrics(
    actual: np.ndarray,
    predicted: np.ndarray,
) -> dict:
    error = predicted - actual

    return {
        "MAE": float(np.mean(np.abs(error))),
        "RMSE": float(np.sqrt(np.mean(error ** 2))),
        "MAPE": float(
            np.mean(np.abs(error / actual)) * 100
        ),
    }


# Score both models against the same observed test targets at each horizon.
def evaluate_test_predictions(
    data: pd.DataFrame,
    predictions: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    keys = GROUP_KEYS + ["date"]

    records = []
    actual_values = []

    predicted_values = {
        "Naive Forecast": [],
        "BiLSTM": [],
    }

    for horizon in HORIZONS:
        target_column = f"target_price_h{horizon}"
        champion_column = f"champion_h{horizon}"
        challenger_column = f"challenger_h{horizon}"

        actual = data.loc[
            data[f"split_h{horizon}"] == "test",
            keys + [target_column],
        ]

        # Keep every test target in the join so missing predictions surface as errors.
        merged = actual.merge(
            predictions[
                keys + [
                    champion_column,
                    challenger_column,
                ]
            ],
            on=keys,
            how="left",
            validate="one_to_one",
        )

        if merged[
            [champion_column, challenger_column]
        ].isna().any().any():
            raise ValueError(
                f"Missing test predictions for H+{horizon}"
            )

        y_true = merged[target_column].to_numpy(
            dtype=np.float64
        )

        actual_values.append(y_true)

        model_columns = {
            "Naive Forecast": champion_column,
            "BiLSTM": challenger_column,
        }

        for model_name, column in model_columns.items():
            y_pred = merged[column].to_numpy(
                dtype=np.float64
            )

            predicted_values[model_name].append(y_pred)

            records.append({
                "model": model_name,
                "horizon": horizon,
                "samples": len(y_true),
                **calculate_metrics(y_true, y_pred),
            })

    horizon_metrics = pd.DataFrame(records)

    # Pool all test targets so overall scores reflect the number of samples at each horizon.
    all_actual = np.concatenate(actual_values)

    overall_records = []

    for model_name, values in predicted_values.items():
        all_predictions = np.concatenate(values)

        overall_records.append({
            "model": model_name,
            "samples": len(all_actual),
            **calculate_metrics(
                all_actual,
                all_predictions,
            ),
        })

    overall_metrics = pd.DataFrame(overall_records)

    naive_mae = overall_metrics.loc[
        overall_metrics["model"] == "Naive Forecast",
        "MAE",
    ].iloc[0]

    overall_metrics["improvement_vs_naive_pct"] = (
        (naive_mae - overall_metrics["MAE"])
        / naive_mae
        * 100
    )

    return horizon_metrics, overall_metrics


# Run held-out evaluation and save metrics alongside forecasts for the latest origin.
def run_pipeline(
    input_path: Path,
    policy_path: Path,
    output_dir: Path,
) -> None:
    logger.info("Loading modeling dataset")

    data = pd.read_csv(
        input_path,
        parse_dates=["date", "last_observed_date"],
        low_memory=False,
    )

    # Generate predictions without using targets
    logger.info("Running champion and challenger inference")

    predictions = predict(
        data=data,
        policy_path=policy_path,
        start_date=SPLIT_PERIODS["test"][0],
    )

    # Historical test evaluation
    horizon_metrics, overall_metrics = (
        evaluate_test_predictions(
            data,
            predictions,
        )
    )

    print("\nTEST MAE BY HORIZON")

    print(
        horizon_metrics.pivot(
            index="horizon",
            columns="model",
            values="MAE",
        ).round(3).to_string()
    )

    print("\nOVERALL TEST PERFORMANCE")

    print(
        overall_metrics.round(3).to_string(index=False)
    )

    # Latest forecasts
    latest_date = data["date"].max()

    latest_predictions = predictions.loc[
        predictions["date"] == latest_date
    ].copy()

    latest_forecasts = format_forecasts(
        latest_predictions
    )

    print("\nLATEST FORECAST SUMMARY")
    print(f"Origin date: {latest_date.date()}")
    print(f"Available series: {len(latest_predictions):,}")
    print(f"Forecast records: {len(latest_forecasts):,}")

    print(
        latest_forecasts[
            [
                "province",
                "commodity",
                "horizon",
                "champion_prediction",
                "challenger_prediction",
            ]
        ].head(14).round(2).to_string(index=False)
    )

    # Save evaluation and forecast outputs
    output_dir.mkdir(parents=True, exist_ok=True)

    horizon_metrics.to_csv(
        output_dir / "model_test_metrics.csv",
        index=False,
    )

    overall_metrics.to_csv(
        output_dir / "model_test_overall.csv",
        index=False,
    )

    latest_forecasts.to_csv(
        output_dir / "latest_forecasts.csv.gz",
        index=False,
        compression="gzip",
    )

    logger.info("Outputs saved to %s", output_dir)
    logger.info("Model evaluation completed")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Evaluate forecasting models"
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=Path(
            "data/processed/modeling_dataset.csv.gz"
        ),
    )

    parser.add_argument(
        "--policy",
        type=Path,
        default=Path("models/forecast_policy.json"),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("reports/_modular_check"),
    )

    args = parser.parse_args()

    run_pipeline(
        input_path=args.input,
        policy_path=args.policy,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    main()