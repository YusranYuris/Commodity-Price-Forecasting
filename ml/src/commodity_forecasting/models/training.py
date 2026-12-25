# Fit the BiLSTM challenger and select its checkpoint using validation error.
import logging
import random
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch

from sklearn.preprocessing import StandardScaler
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


# Collect model settings, optimization parameters, and the seed for a training run.
@dataclass
class TrainingConfig:
    sequence_length: int = 20
    hidden_size: int = 32
    batch_size: int = 512
    epochs: int = 12
    patience: int = 3
    learning_rate: float = 0.001
    weight_decay: float = 0.0001
    gradient_clip: float = 1.0
    delta_scale: float = 1000.0
    prediction_floor: float = 1.0
    seed: int = 42


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


# Fit the scaler and category mappings on training dates to prevent leakage.
def fit_preprocessor(
    data: pd.DataFrame,
    train_period: list[str],
    config: TrainingConfig,
) -> dict:
    train_data = data.loc[
        data["date"].between(*train_period)
    ]

    if train_data.empty:
        raise ValueError("Training data is empty")

    # Fit numerical scaler
    x_num = train_data[NUMERICAL_FEATURES].to_numpy(
        dtype=np.float32,
        copy=True,
    )

    x_num[~np.isfinite(x_num)] = np.nan

    scaler = StandardScaler()
    scaler.fit(x_num)

    if not np.isfinite(scaler.mean_).all():
        raise ValueError("Invalid scaler statistics")

    # Fit categorical mappings
    category_maps = {}

    for column in CATEGORICAL_FEATURES:
        values = sorted(
            train_data[column].dropna().unique()
        )

        category_maps[column] = {
            value: index + 1
            for index, value in enumerate(values)
        }

    return {
        "scaler": scaler,
        "category_maps": category_maps,
        "numerical_features": NUMERICAL_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "sequence_length": config.sequence_length,
        "delta_scale": config.delta_scale,
        "prediction_floor": config.prediction_floor,
        "horizons": HORIZONS,
    }


# Check that split labels use eligible windows and valid targets for each horizon.
def build_split_mask(
    data: pd.DataFrame,
    split_name: str,
    period: list[str],
    sequence_length: int,
) -> np.ndarray:
    start, end = map(pd.Timestamp, period)

    # Allow earlier history in the window while keeping origins and targets in the split.
    sequence_valid = valid_sequence_mask(
        data,
        sequence_length,
    )

    base_valid = (
        data["feature_ready"].eq(True)
        & sequence_valid
        & data["price_t"].gt(0)
        & np.isfinite(data["price_t"])
        & data["date"].between(start, end)
    )

    masks = []

    for horizon in HORIZONS:
        assigned = data[
            f"split_h{horizon}"
        ].eq(split_name)

        target_dates = pd.to_datetime(
            data[f"target_date_h{horizon}"]
        )

        target_prices = data[
            f"target_price_h{horizon}"
        ]

        valid = (
            base_valid
            & target_dates.between(start, end)
            & (target_dates > data["date"])
            & target_prices.gt(0)
            & np.isfinite(target_prices)
        )

        if (assigned & ~valid).any():
            raise ValueError(
                f"Invalid {split_name} sample at H+{horizon}"
            )

        masks.append(
            (assigned & valid).to_numpy()
        )

    return np.column_stack(masks)


# Compute validation MAE in price units for each horizon using eligible targets.
def validate_epoch(
    model: BiLSTMForecaster,
    loader: DataLoader,
    actual_prices: np.ndarray,
    anchor_prices: np.ndarray,
    validation_mask: np.ndarray,
    config: TrainingConfig,
    device: torch.device,
) -> np.ndarray:
    model.eval()

    absolute_errors = np.zeros(
        len(HORIZONS),
        dtype=np.float64,
    )

    sample_counts = np.zeros(
        len(HORIZONS),
        dtype=np.int64,
    )

    with torch.inference_mode():
        for batch_num, batch_cat, positions in loader:
            indices = positions.numpy()

            predicted_delta = model(
                batch_num.to(device),
                batch_cat.to(device),
            ).cpu().numpy()

            predicted_prices = np.maximum(
                anchor_prices[indices, None]
                + predicted_delta * config.delta_scale,
                config.prediction_floor,
            )

            mask = validation_mask[indices]

            errors = np.where(
                mask,
                np.abs(
                    predicted_prices
                    - actual_prices[indices]
                ),
                0.0,
            )

            absolute_errors += errors.sum(axis=0)
            sample_counts += mask.sum(axis=0)

    if (sample_counts == 0).any():
        raise ValueError(
            "Validation samples missing for some horizons"
        )

    return absolute_errors / sample_counts


# Train on observed price changes and return the best checkpoint with its preprocessing.
def train_bilstm(
    data: pd.DataFrame,
    split_periods: dict,
    config: TrainingConfig,
    device: torch.device,
):
    set_seed(config.seed)

    train_period = split_periods["train"]
    validation_period = split_periods["validation"]

    if pd.Timestamp(train_period[1]) >= pd.Timestamp(
        validation_period[0]
    ):
        raise ValueError("Training and validation overlap")

    # Exclude test-period observations
    df = data.loc[
        data["date"] <= pd.Timestamp(validation_period[1])
    ].sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)

    preprocessor = fit_preprocessor(
        df,
        train_period,
        config,
    )

    x_num, x_cat = transform_inputs(
        df,
        preprocessor,
    )

    target_columns = [
        f"target_price_h{horizon}"
        for horizon in HORIZONS
    ]

    actual_prices = df[target_columns].to_numpy(
        dtype=np.float64
    )

    anchor_prices = df["price_t"].to_numpy(
        dtype=np.float32
    ).astype(np.float64)

    # Scale price changes from the origin to keep regression targets in a smaller range.
    target_delta = (
        (actual_prices - anchor_prices[:, None])
        / config.delta_scale
    ).astype(np.float32)

    # Use finite placeholders for missing changes and exclude them with the target masks.
    target_delta[
        ~np.isfinite(target_delta)
    ] = 0.0

    # Horizon-specific supervision masks
    train_mask = build_split_mask(
        df,
        "train",
        train_period,
        config.sequence_length,
    )

    validation_mask = build_split_mask(
        df,
        "validation",
        validation_period,
        config.sequence_length,
    )

    train_positions = np.flatnonzero(
        train_mask.any(axis=1)
    )

    validation_positions = np.flatnonzero(
        validation_mask.any(axis=1)
    )

    if not len(train_positions) or not len(validation_positions):
        raise ValueError("Empty training or validation dataset")

    train_dataset = ForecastSequenceDataset(
        x_num,
        x_cat,
        train_positions,
        config.sequence_length,
    )

    validation_dataset = ForecastSequenceDataset(
        x_num,
        x_cat,
        validation_positions,
        config.sequence_length,
    )

    # Seed batch shuffling so runs with the same seed use the same sample order.
    train_loader = DataLoader(
        train_dataset,
        batch_size=config.batch_size,
        shuffle=True,
        num_workers=0,
        generator=torch.Generator().manual_seed(config.seed),
    )

    validation_loader = DataLoader(
        validation_dataset,
        batch_size=config.batch_size,
        shuffle=False,
        num_workers=0,
    )

    category_sizes = [
        len(preprocessor["category_maps"][column]) + 1
        for column in CATEGORICAL_FEATURES
    ]

    model = BiLSTMForecaster(
        input_size=x_num.shape[1],
        category_sizes=category_sizes,
        hidden_size=config.hidden_size,
        n_horizons=len(HORIZONS),
    ).to(device)

    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config.learning_rate,
        weight_decay=config.weight_decay,
    )

    logger.info(
        "Training origins: %s",
        f"{len(train_positions):,}",
    )

    logger.info(
        "Validation origins: %s",
        f"{len(validation_positions):,}",
    )

    best_state = None
    best_epoch = 0
    best_validation_mae = float("inf")
    best_horizon_mae = None

    patience_counter = 0
    history = []

    # Train on the available targets and use validation MAE to select the best epoch.
    for epoch in range(1, config.epochs + 1):
        model.train()

        total_error = 0.0
        total_samples = 0

        for batch_num, batch_cat, positions in train_loader:
            indices = positions.numpy()

            batch_num = batch_num.to(device)
            batch_cat = batch_cat.to(device)

            target = torch.from_numpy(
                target_delta[indices]
            ).to(device)

            mask = torch.from_numpy(
                train_mask[indices]
            ).to(device)

            optimizer.zero_grad(set_to_none=True)

            predicted = model(
                batch_num,
                batch_cat,
            )

            absolute_error = torch.abs(
                predicted - target
            )

            loss = absolute_error[mask].mean()

            if not torch.isfinite(loss):
                raise ValueError("Non-finite training loss")

            loss.backward()

            torch.nn.utils.clip_grad_norm_(
                model.parameters(),
                config.gradient_clip,
            )

            optimizer.step()

            sample_count = int(mask.sum().item())

            total_error += loss.item() * sample_count
            total_samples += sample_count

        train_mae = (
            total_error / total_samples
            * config.delta_scale
        )

        horizon_mae = validate_epoch(
            model,
            validation_loader,
            actual_prices,
            anchor_prices,
            validation_mask,
            config,
            device,
        )

        validation_mae = float(horizon_mae.mean())

        if not np.isfinite(validation_mae):
            raise ValueError("Non-finite validation MAE")

        logger.info(
            "Epoch %02d/%02d | Train MAE: %,.3f | Val MAE: %,.3f"
            if False else
            "Epoch %02d/%02d | Train MAE: %.3f | Val MAE: %.3f",
            epoch,
            config.epochs,
            train_mae,
            validation_mae,
        )

        history.append({
            "epoch": epoch,
            "train_mae": train_mae,
            "validation_mae": validation_mae,
            **{
                f"val_mae_h{horizon}": float(value)
                for horizon, value in zip(
                    HORIZONS,
                    horizon_mae,
                )
            },
        })

        # Early stopping
        if validation_mae < best_validation_mae:
            best_validation_mae = validation_mae
            best_epoch = epoch
            best_horizon_mae = horizon_mae.copy()

            # Copy the best weights so later training cannot change the saved checkpoint.
            best_state = {
                key: value.detach().cpu().clone()
                for key, value in model.state_dict().items()
            }

            patience_counter = 0

        else:
            patience_counter += 1

            if patience_counter >= config.patience:
                logger.info("Early stopping triggered")
                break

    if best_state is None:
        raise RuntimeError("No valid model checkpoint")

    checkpoint = {
        "architecture": "BiLSTM",
        "state_dict": best_state,
        "input_size": int(x_num.shape[1]),
        "category_sizes": category_sizes,
        "hidden_size": config.hidden_size,
        "horizons": HORIZONS,
        "sequence_length": config.sequence_length,
        "delta_scale": config.delta_scale,
        "best_epoch": best_epoch,
    }

    summary = {
        "best_epoch": best_epoch,
        "best_validation_mae": best_validation_mae,
        "training_origins": int(len(train_positions)),
        "validation_origins": int(len(validation_positions)),
        "training_targets": train_mask.sum(axis=0).tolist(),
        "validation_targets": validation_mask.sum(axis=0).tolist(),
        "validation_mae_by_horizon": {
            f"H+{horizon}": float(value)
            for horizon, value in zip(
                HORIZONS,
                best_horizon_mae,
            )
        },
    }

    return (
        checkpoint,
        preprocessor,
        pd.DataFrame(history),
        summary,
    )