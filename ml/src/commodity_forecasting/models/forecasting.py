# Load the forecast policy and produce persistence and BiLSTM forecasts side by side.
import json
import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch

from torch.utils.data import DataLoader

from commodity_forecasting.config import (
    GROUP_KEYS,
    HORIZONS,
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES,
)

from commodity_forecasting.models.bilstm import (
    BiLSTMForecaster,
    ForecastSequenceDataset,
    transform_inputs,
    valid_sequence_mask,
)


logger = logging.getLogger(__name__)


# Load the challenger checkpoint and preprocessor under the configured serving policy.
def load_forecasters(
    policy_path: Path,
    device: torch.device,
    project_root: Path = Path("."),
):
    with policy_path.open(
        "r", encoding="utf-8"
    ) as file:
        policy = json.load(file)

    # Require persistence to serve actively and keep the BiLSTM in shadow mode.
    if policy["champion"]["strategy"] != "persistence":
        raise ValueError("Unsupported champion strategy")

    if policy["challenger"]["name"].lower() != "bilstm":
        raise ValueError("Unsupported challenger model")

    if policy["champion"]["serving_mode"] != "active":
        raise ValueError("Invalid champion serving mode")

    if policy["challenger"]["serving_mode"] != "shadow":
        raise ValueError("Invalid challenger serving mode")

    model_path = (
        project_root
        / policy["challenger"]["model_path"]
    )

    preprocessor_path = (
        project_root
        / policy["challenger"]["preprocessor_path"]
    )

    preprocessor = joblib.load(preprocessor_path)

    checkpoint = torch.load(
        model_path,
        map_location="cpu",
        weights_only=True,
    )

    # Check that feature order, horizons, and window settings match the saved artifacts.
    if list(preprocessor["numerical_features"]) != NUMERICAL_FEATURES:
        raise ValueError("Numerical feature mismatch")

    if list(preprocessor["categorical_features"]) != CATEGORICAL_FEATURES:
        raise ValueError("Categorical feature mismatch")

    if list(checkpoint["horizons"]) != HORIZONS:
        raise ValueError("Model horizon mismatch")

    if list(policy["forecast_horizons"]) != HORIZONS:
        raise ValueError("Policy horizon mismatch")

    if checkpoint["sequence_length"] != preprocessor["sequence_length"]:
        raise ValueError("Sequence length mismatch")

    if checkpoint["delta_scale"] != preprocessor["delta_scale"]:
        raise ValueError("Delta scale mismatch")

    model = BiLSTMForecaster(
        input_size=checkpoint["input_size"],
        category_sizes=checkpoint["category_sizes"],
        hidden_size=checkpoint["hidden_size"],
        n_horizons=len(checkpoint["horizons"]),
    )

    model.load_state_dict(checkpoint["state_dict"])
    model = model.to(device)
    model.eval()

    return model, preprocessor, policy


# Forecast every eligible origin for both models without using future target values.
def predict(
    data: pd.DataFrame,
    policy_path: Path,
    start_date: str | None = None,
    end_date: str | None = None,
    batch_size: int = 512,
) -> pd.DataFrame:
    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    logger.info("Inference device: %s", device)

    model, preprocessor, policy = load_forecasters(
        policy_path,
        device,
    )

    df = data.sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)

    sequence_length = preprocessor["sequence_length"]

    # Select eligible forecast origins
    eligible = (
        df["feature_ready"].eq(True)
        & valid_sequence_mask(df, sequence_length)
        & df["price_t"].notna()
    )

    # Filter forecast origins by date while retaining earlier rows for their input windows.
    if start_date is not None:
        eligible &= df["date"] >= pd.Timestamp(start_date)

    if end_date is not None:
        eligible &= df["date"] <= pd.Timestamp(end_date)

    positions = np.flatnonzero(eligible.to_numpy())

    if len(positions) == 0:
        raise ValueError("No eligible forecast origins")

    # Prepare BiLSTM inputs
    x_num, x_cat = transform_inputs(
        df,
        preprocessor,
    )

    sequence_data = ForecastSequenceDataset(
        x_num=x_num,
        x_cat=x_cat,
        positions=positions,
        sequence_length=sequence_length,
    )

    loader = DataLoader(
        sequence_data,
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
    )

    # Run the challenger in batches while preserving the order of forecast origins.
    delta_batches = []

    with torch.inference_mode():
        for batch_num, batch_cat, _ in loader:
            batch_num = batch_num.to(device)
            batch_cat = batch_cat.to(device)

            delta = model(batch_num, batch_cat)

            delta_batches.append(
                delta.cpu().numpy()
            )

    predicted_delta = np.concatenate(
        delta_batches,
        axis=0,
    )

    metadata = [
        "date",
        *GROUP_KEYS,
        "unit",
        "price_t",
        "last_observed_date",
    ]

    predictions = df.iloc[positions][metadata].copy()

    current_price = predictions[
        "price_t"
    ].to_numpy(dtype=np.float64)

    anchor = predictions["price_t"].to_numpy(
        dtype=np.float32
    ).astype(np.float64)

    # Recover predicted prices
    challenger_prices = np.maximum(
        anchor[:, None]
        + predicted_delta * preprocessor["delta_scale"],
        preprocessor["prediction_floor"],
    )

    if not np.isfinite(challenger_prices).all():
        raise ValueError("Non-finite model predictions")

    # Champion and challenger predictions
    for index, horizon in enumerate(HORIZONS):
        predictions[f"champion_h{horizon}"] = current_price

        predictions[f"challenger_h{horizon}"] = (
            challenger_prices[:, index]
        )

    logger.info(
        "Predicted forecast origins: %s",
        f"{len(predictions):,}",
    )

    return predictions.reset_index(drop=True)


# Reshape predictions to one row per series, origin, and reporting horizon.
def format_forecasts(
    predictions: pd.DataFrame,
) -> pd.DataFrame:
    frames = []

    metadata = [
        "date",
        *GROUP_KEYS,
        "unit",
        "price_t",
        "last_observed_date",
    ]

    for horizon in HORIZONS:
        frame = predictions[metadata].copy()

        frame["horizon"] = horizon
        frame["horizon_unit"] = "reporting_period"

        frame["champion_prediction"] = predictions[
            f"champion_h{horizon}"
        ]

        frame["challenger_prediction"] = predictions[
            f"challenger_h{horizon}"
        ]

        frames.append(frame)

    forecasts = pd.concat(
        frames,
        ignore_index=True,
    )

    forecasts = forecasts.rename(
        columns={"date": "origin_date"}
    )

    return forecasts.sort_values(
        GROUP_KEYS + ["origin_date", "horizon"]
    ).reset_index(drop=True)