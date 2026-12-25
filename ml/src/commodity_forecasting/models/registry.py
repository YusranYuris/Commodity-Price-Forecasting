import joblib
import mlflow
import numpy as np
import pandas as pd
import torch

from commodity_forecasting.config import (
    GROUP_KEYS,
    HORIZONS,
    FEATURE_COLUMNS,
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES,
)

from commodity_forecasting.models.bilstm import (
    BiLSTMForecaster,
    transform_inputs,
    valid_sequence_mask,
)


REGISTRY_MODEL_NAME = "commodity-price-forecasting"

SEQUENCE_LENGTH = 20

INPUT_COLUMNS = [
    "date",
    "market_type",
    "reporting_period",
    *FEATURE_COLUMNS,
]

OUTPUT_COLUMNS = [
    f"prediction_h{horizon}"
    for horizon in HORIZONS
]


def prepare_model_input(
    data: pd.DataFrame,
    origin_date,
) -> pd.DataFrame:
    df = data.sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)

    eligible = (
        df["date"].eq(pd.Timestamp(origin_date))
        & df["feature_ready"].eq(True)
        & valid_sequence_mask(df, SEQUENCE_LENGTH)
        & df["price_t"].gt(0)
        & np.isfinite(df["price_t"])
    )

    positions = np.flatnonzero(
        eligible.to_numpy()
    )

    if len(positions) == 0:
        raise ValueError("No eligible forecast origins")

    offsets = np.arange(
        SEQUENCE_LENGTH - 1,
        -1,
        -1,
    )

    indices = positions[:, None] - offsets

    windows = df.iloc[
        indices.ravel()
    ][INPUT_COLUMNS].copy()

    windows["reporting_period"] = (
        windows["reporting_period"].astype("int64")
    )

    windows[NUMERICAL_FEATURES] = (
        windows[NUMERICAL_FEATURES].astype("float64")
    )

    return windows.reset_index(drop=True)


def validate_model_input(
    model_input: pd.DataFrame,
) -> tuple[pd.DataFrame, np.ndarray]:
    missing = set(INPUT_COLUMNS) - set(model_input.columns)

    if missing:
        raise ValueError(f"Missing input columns: {missing}")

    df = model_input[INPUT_COLUMNS].copy()

    df["date"] = pd.to_datetime(df["date"])

    df = df.sort_values(
        GROUP_KEYS + ["reporting_period"]
    ).reset_index(drop=True)

    if df.empty:
        raise ValueError("Empty model input")

    if df[GROUP_KEYS].isna().any().any():
        raise ValueError("Missing series identifiers")

    grouped = df.groupby(GROUP_KEYS, sort=False)

    if not grouped.size().eq(SEQUENCE_LENGTH).all():
        raise ValueError(
            "Each series must contain exactly 20 reporting periods"
        )

    differences = grouped[
        "reporting_period"
    ].diff().dropna()

    if not differences.eq(1).all():
        raise ValueError("Non-consecutive reporting periods")

    end_positions = grouped.tail(1).index.to_numpy()

    anchors = df.iloc[
        end_positions
    ]["price_t"].to_numpy(dtype=np.float64)

    if not np.isfinite(anchors).all() or (anchors <= 0).any():
        raise ValueError("Invalid anchor prices")

    return df, end_positions


def format_predictions(
    data: pd.DataFrame,
    end_positions: np.ndarray,
    prices: np.ndarray,
) -> pd.DataFrame:
    if prices.shape != (
        len(end_positions), len(HORIZONS)
    ):
        raise ValueError("Invalid prediction shape")

    if not np.isfinite(prices).all():
        raise ValueError("Non-finite predictions")

    if (prices <= 0).any():
        raise ValueError("Invalid predicted prices")

    result = data.iloc[end_positions][
        ["date", *GROUP_KEYS]
    ].reset_index(drop=True)

    for index, column in enumerate(OUTPUT_COLUMNS):
        result[column] = prices[:, index]

    return result


class NaiveForecastModel(mlflow.pyfunc.PythonModel):
    def predict(self, context, model_input, params=None):
        df, positions = validate_model_input(
            model_input
        )

        anchors = df.iloc[
            positions
        ]["price_t"].to_numpy(dtype=np.float64)

        prices = np.repeat(
            anchors[:, None],
            len(HORIZONS),
            axis=1,
        )

        return format_predictions(
            df,
            positions,
            prices,
        )


class BiLSTMRegistryModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context):
        self.preprocessor = joblib.load(
            context.artifacts["preprocessor"]
        )

        checkpoint = torch.load(
            context.artifacts["checkpoint"],
            map_location="cpu",
            weights_only=True,
        )

        if checkpoint["sequence_length"] != SEQUENCE_LENGTH:
            raise ValueError("Sequence length mismatch")

        if list(checkpoint["horizons"]) != HORIZONS:
            raise ValueError("Forecast horizon mismatch")

        if checkpoint["delta_scale"] != self.preprocessor["delta_scale"]:
            raise ValueError("Delta scale mismatch")

        if self.preprocessor["sequence_length"] != SEQUENCE_LENGTH:
            raise ValueError("Preprocessor sequence length mismatch")

        if list(self.preprocessor["numerical_features"]) != NUMERICAL_FEATURES:
            raise ValueError("Numerical feature mismatch")

        if list(self.preprocessor["categorical_features"]) != CATEGORICAL_FEATURES:
            raise ValueError("Categorical feature mismatch")

        self.model = BiLSTMForecaster(
            input_size=checkpoint["input_size"],
            category_sizes=checkpoint["category_sizes"],
            hidden_size=checkpoint["hidden_size"],
            n_horizons=len(HORIZONS),
        )

        self.model.load_state_dict(
            checkpoint["state_dict"]
        )

        self.model.eval()

    def predict(self, context, model_input, params=None):
        df, positions = validate_model_input(
            model_input
        )

        x_num, x_cat = transform_inputs(
            df,
            self.preprocessor,
        )

        offsets = np.arange(
            SEQUENCE_LENGTH - 1,
            -1,
            -1,
        )

        delta_batches = []

        with torch.inference_mode():
            for start in range(0, len(positions), 512):
                ends = positions[start:start + 512]

                indices = (
                    ends[:, None] - offsets
                )

                batch_num = torch.from_numpy(
                    x_num[indices]
                )

                batch_cat = torch.from_numpy(
                    x_cat[ends]
                )

                delta = self.model(
                    batch_num,
                    batch_cat,
                ).numpy()

                delta_batches.append(delta)

        predicted_delta = np.concatenate(
            delta_batches,
            axis=0,
        )

        anchors = df.iloc[
            positions
        ]["price_t"].to_numpy(
            dtype=np.float32
        ).astype(np.float64)

        prices = np.maximum(
            anchors[:, None]
            + predicted_delta
            * self.preprocessor["delta_scale"],
            self.preprocessor["prediction_floor"],
        )

        return format_predictions(
            df,
            positions,
            prices,
        )