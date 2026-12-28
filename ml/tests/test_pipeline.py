# Test data preparation, feature generation, and forecasting behavior.

import numpy as np
import pandas as pd
import pytest

from commodity_forecasting.config import (
    FEATURE_COLUMNS,
    GROUP_KEYS,
    MARKET_TYPE,
    HORIZONS,
)
from commodity_forecasting.data.preparation import clean_prices
from commodity_forecasting.features.engineering import build_features
from commodity_forecasting.features.targets import (
    build_targets,
    assign_temporal_splits,
)
from commodity_forecasting.models.registry import (
    NaiveForecastModel,
    prepare_model_input,
    validate_model_input,
)


# Create two synthetic price series across the train-validation boundary.
@pytest.fixture
def raw_data():
    dates = pd.bdate_range("2025-11-03", periods=60)
    records = []

    for province, base_price in [("Aceh", 30000), ("Bali", 40000)]:
        for index, date in enumerate(dates):
            records.append({
                "date": date,
                "province": province,
                "commodity": "bawang_merah",
                "category": "bawang_merah",
                "market_type": MARKET_TYPE,
                "unit": "kg",
                "price": float(base_price + index * 100),
                "source_file": "synthetic.xlsx",
            })

    return pd.DataFrame(records)


@pytest.fixture
def features(raw_data):
    return build_features(clean_prices(raw_data))


# Check that forward filling preserves actual prices and respects series boundaries.
def test_forward_fill(raw_data):
    raw_data.loc[1:4, "price"] = np.nan

    bali_first = raw_data.index[raw_data["province"].eq("Bali")][0]
    raw_data.loc[bali_first, "price"] = np.nan

    cleaned = clean_prices(raw_data)
    aceh = cleaned[cleaned["province"].eq("Aceh")].reset_index(drop=True)
    bali = cleaned[cleaned["province"].eq("Bali")].reset_index(drop=True)

    assert aceh.loc[1:4, "price"].isna().all()
    assert aceh.loc[1:3, "price_history"].eq(30000).all()
    assert aceh.loc[1:3, "price_is_imputed"].all()
    assert pd.isna(aceh.loc[4, "price_history"])
    assert pd.isna(bali.loc[0, "price_history"])


# Check lag and rolling features against known historical values.
def test_feature_calculation(features):
    aceh = features[features["province"].eq("Aceh")].reset_index(drop=True)
    bali = features[features["province"].eq("Bali")].reset_index(drop=True)

    assert bool(aceh.loc[30, "feature_ready"])
    assert aceh.loc[30, "price_t"] == 33000
    assert aceh.loc[30, "lag_1"] == 32900
    assert aceh.loc[30, "lag_20"] == 31000
    assert aceh.loc[30, "rolling_mean_5"] == pytest.approx(32800)

    assert pd.isna(bali.loc[0, "lag_1"])
    assert bali.loc[30, "lag_1"] == 42900


# Changing future prices must not change previously generated features.
def test_no_feature_leakage(raw_data):
    cutoff = pd.Timestamp("2025-12-15")

    original = build_features(clean_prices(raw_data))

    modified_data = raw_data.copy()
    modified_data.loc[modified_data["date"] > cutoff, "price"] *= 2

    modified = build_features(clean_prices(modified_data))

    columns = ["date", "market_type", *FEATURE_COLUMNS]

    original_history = original.loc[
        original["date"] <= cutoff, columns
    ].reset_index(drop=True)

    modified_history = modified.loc[
        modified["date"] <= cutoff, columns
    ].reset_index(drop=True)

    pd.testing.assert_frame_equal(original_history, modified_history)


# Verify that forecast targets use observed prices instead of imputed prices.
def test_target_generation(raw_data):
    raw_data.loc[30, "price"] = np.nan

    dataset = build_targets(build_features(clean_prices(raw_data)))
    aceh = dataset[dataset["province"].eq("Aceh")].reset_index(drop=True)

    assert pd.notna(aceh.loc[30, "price_history"])
    assert pd.isna(aceh.loc[29, "target_price_h1"])
    assert aceh.loc[29, "target_price_h2"] == 33100

    assert aceh.loc[29, "target_date_h1"] == aceh.loc[30, "date"]
    assert pd.isna(aceh.iloc[-1]["target_price_h1"])


# Verify that horizons follow reporting periods rather than calendar days.
def test_reporting_period_targets(features):
    dataset = build_targets(features)

    aceh = dataset[dataset["province"].eq("Aceh")].reset_index(drop=True)
    friday = aceh.loc[aceh["date"].eq("2025-12-05")].iloc[0]

    assert friday["target_date_h1"] == pd.Timestamp("2025-12-08")


# Exclude forecast targets that cross a temporal split boundary.
def test_temporal_split(features):
    dataset = assign_temporal_splits(build_targets(features))

    aceh = dataset[dataset["province"].eq("Aceh")].set_index("date")

    assert aceh.loc["2025-12-30", "split_h1"] == "train"
    assert aceh.loc["2025-12-30", "split_h2"] == "excluded"
    assert aceh.loc["2026-01-01", "split_h1"] == "validation"


# Check that model input contains one complete window per series.
def test_model_input(features):
    origin_date = features["date"].max()
    windows = prepare_model_input(features, origin_date)

    assert len(windows) == 40
    assert windows.groupby(GROUP_KEYS).size().eq(20).all()

    _, positions = validate_model_input(windows)

    assert len(positions) == 2


# Reject incomplete or non-consecutive forecasting windows.
@pytest.mark.parametrize("invalid_type", ["incomplete", "non_consecutive"])
def test_invalid_model_input(features, invalid_type):
    windows = prepare_model_input(features, features["date"].max())

    if invalid_type == "incomplete":
        windows = windows.iloc[1:].copy()
    else:
        windows.loc[0, "reporting_period"] -= 5

    with pytest.raises(ValueError):
        validate_model_input(windows)


# The persistence baseline must repeat the origin price for every horizon.
def test_naive_forecast(features):
    origin_date = features["date"].max()
    windows = prepare_model_input(features, origin_date)

    model = NaiveForecastModel()
    predictions = model.predict(None, windows)

    assert len(predictions) == 2

    origin_prices = (
        features[features["date"].eq(origin_date)]
        .set_index(GROUP_KEYS)["price_t"]
    )

    predictions = predictions.set_index(GROUP_KEYS)

    for horizon in HORIZONS:
        np.testing.assert_allclose(
            predictions[f"prediction_h{horizon}"].sort_index(),
            origin_prices.sort_index(),
        )