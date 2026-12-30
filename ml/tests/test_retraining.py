# Validate the retraining decision under different monitoring conditions.

import pytest

from commodity_forecasting.pipelines.training.retrain_model import (
    decide_retraining,
    build_retraining_split,
)

import numpy as np
import pandas as pd

from commodity_forecasting.config import HORIZONS
from commodity_forecasting.models.training import build_split_mask

@pytest.mark.parametrize(
    "quality_ok, periods, psi, expected",
    [
        (False, 100, 0.50, False),
        (True, 10, 0.50, False),
        (True, 30, 0.02, False),
        (True, 30, 0.30, True),
        (True, 60, 0.02, True),
    ],
)
def test_retraining_decision(
    quality_ok,
    periods,
    psi,
    expected,
):
    decision, reason = decide_retraining(
        quality_ok,
        periods,
        psi,
    )

    assert decision == expected
    assert reason

def test_expanding_retraining_split():
    dates = pd.Series(
        pd.bdate_range("2026-01-01", periods=60)
    )

    data = pd.DataFrame({
        "province": "Jawa Timur",
        "commodity": "bawang_merah",
        "market_type": "pasar_tradisional",
        "date": dates,
        "reporting_period": range(len(dates)),
        "feature_ready": True,
        "price_t": 10000.0,
    })

    for horizon in HORIZONS:
        target_dates = dates.shift(-horizon)

        data[f"target_date_h{horizon}"] = target_dates

        data[f"target_price_h{horizon}"] = np.where(
            target_dates.notna(),
            10000.0,
            np.nan,
        )

        data[f"split_h{horizon}"] = "test"

    result, periods = build_retraining_split(data)

    assert periods["train"][1] == dates.iloc[39].strftime("%Y-%m-%d")
    assert periods["validation"][0] == dates.iloc[40].strftime("%Y-%m-%d")

    for horizon in HORIZONS:
        assert data[f"split_h{horizon}"].eq("test").all()

        crossing = (
            result["date"].lt(dates.iloc[40])
            & result[f"target_date_h{horizon}"].ge(dates.iloc[40])
        )

        assert result.loc[
            crossing, f"split_h{horizon}"
        ].eq("excluded").all()

    for name, period in periods.items():
        mask = build_split_mask(
            result,
            name,
            period,
            sequence_length=20,
        )

        assert mask.any(axis=0).all()