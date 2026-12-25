# Define the BiLSTM and the input transformations shared by training and inference.
import numpy as np
import pandas as pd
import torch

from torch import nn
from torch.utils.data import Dataset

from commodity_forecasting.config import GROUP_KEYS


# Combine a historical feature window with series embeddings to predict price changes.
class BiLSTMForecaster(nn.Module):
    def __init__(
        self,
        input_size: int,
        category_sizes: list[int],
        hidden_size: int = 32,
        n_horizons: int = 7,
    ):
        super().__init__()

        self.recurrent = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            batch_first=True,
            bidirectional=True,
        )

        self.embeddings = nn.ModuleList([
            nn.Embedding(size, 8)
            for size in category_sizes
        ])

        head_input_size = (
            hidden_size * 2
            + len(category_sizes) * 8
        )

        self.head = nn.Sequential(
            nn.Linear(head_input_size, 32),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(32, n_horizons),
        )

    def forward(self, x_num, x_cat):
        _, state = self.recurrent(x_num)

        hidden = state[0]

        hidden = hidden.transpose(0, 1).reshape(
            x_num.size(0), -1
        )

        embeddings = [
            layer(x_cat[:, i])
            for i, layer in enumerate(self.embeddings)
        ]

        combined = torch.cat(
            [hidden] + embeddings,
            dim=1,
        )

        return self.head(combined)


# Apply the saved scaler and category mappings in the model's feature order.
def transform_inputs(
    data: pd.DataFrame,
    preprocessor: dict,
) -> tuple[np.ndarray, np.ndarray]:
    numerical_features = preprocessor["numerical_features"]
    categorical_features = preprocessor["categorical_features"]

    # Scale numerical features
    raw_num = data[numerical_features].to_numpy(
        dtype=np.float32,
        copy=True,
    )

    raw_num[~np.isfinite(raw_num)] = np.nan

    scaled = preprocessor["scaler"].transform(raw_num)
    scaled = np.asarray(scaled, dtype=np.float32)

    # Missing value indicators
    missing = ~np.isfinite(scaled)

    # Fill missing scaled values with zero and keep a separate flag for them.
    scaled[missing] = 0.0

    x_num = np.concatenate(
        [scaled, missing.astype(np.float32)],
        axis=1,
    )

    # Categorical encoding
    category_maps = preprocessor["category_maps"]

    # Reserve index zero for missing or unseen categories.
    x_cat = np.column_stack([
        data[column]
        .map(category_maps[column])
        .fillna(0)
        .to_numpy(dtype=np.int64)
        for column in categorical_features
    ])

    return x_num, x_cat


# Find complete, consecutive windows in rows sorted by series and date.
def valid_sequence_mask(
    data: pd.DataFrame,
    sequence_length: int,
) -> pd.Series:
    group_position = data.groupby(
        GROUP_KEYS,
        sort=False,
    ).cumcount()

    period_difference = (
        data["reporting_period"]
        - data["reporting_period"].shift(
            sequence_length - 1
        )
    )

    return (
        group_position.ge(sequence_length - 1)
        & period_difference.eq(sequence_length - 1)
    )


# Return a numerical history window and the categories at its forecast origin.
class ForecastSequenceDataset(Dataset):
    def __init__(
        self,
        x_num: np.ndarray,
        x_cat: np.ndarray,
        positions: np.ndarray,
        sequence_length: int,
    ):
        self.x_num = x_num
        self.x_cat = x_cat
        self.positions = positions
        self.sequence_length = sequence_length

    def __len__(self):
        return len(self.positions)

    def __getitem__(self, index):
        end = int(self.positions[index])
        start = end - self.sequence_length + 1

        x_num = torch.from_numpy(
            self.x_num[start:end + 1]
        )

        x_cat = torch.from_numpy(
            self.x_cat[end]
        )

        return x_num, x_cat, end