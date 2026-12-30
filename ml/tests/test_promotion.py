# Verify the promotion gate under different evaluation conditions.

import pandas as pd
import pytest

from commodity_forecasting.pipelines.registry.promote_model import (
    decide_promotion,
    update_alias_pair,
    apply_promotion,
)

from types import SimpleNamespace


def create_summary(
    origins=15,
    coverage=95,
    champion_mae=1000,
    challenger_mae=950,
):
    expected = origins * 696
    evaluated = int(expected * coverage / 100)

    return pd.DataFrame({
        "horizon": range(1, 8),
        "origin_count": origins,
        "expected_points": expected,
        "evaluated_points": evaluated,
        "champion_mae": champion_mae,
        "challenger_mae": challenger_mae,
    })


@pytest.mark.parametrize(
    "origins, coverage, challenger_mae, expected",
    [
        (5, 95, 900, False),
        (15, 70, 900, False),
        (15, 95, 995, False),
        (15, 95, 1050, False),
        (15, 95, 950, True),
    ],
)
def test_promotion_decision(
    origins,
    coverage,
    challenger_mae,
    expected,
):
    summary = create_summary(
        origins=origins,
        coverage=coverage,
        challenger_mae=challenger_mae,
    )

    decision, _ = decide_promotion(summary)

    assert decision == expected


def test_horizon_degradation():
    summary = create_summary()

    summary.loc[
        summary["horizon"] == 7,
        "challenger_mae"
    ] = 1100

    decision, _ = decide_promotion(summary)

    assert decision is False


def test_no_actual_observations():
    summary = create_summary(
        origins=0,
        coverage=0,
    )

    summary["champion_mae"] = float("nan")
    summary["challenger_mae"] = float("nan")

    decision, _ = decide_promotion(summary)

    assert decision is False

# Simulate MLflow registry alias operations without a remote connection.
class FakeRegistry:
    def __init__(self, fail_alias=None):
        self.aliases = {
            "champion": 1,
            "challenger": 2,
        }

        self.fail_alias = fail_alias

    def get_model_version_by_alias(self, name, alias):
        return SimpleNamespace(
            version=str(self.aliases[alias])
        )

    def set_registered_model_alias(self, name, alias, version):
        if alias == self.fail_alias:
            raise RuntimeError("Simulated registry failure")

        self.aliases[alias] = int(version)


def test_alias_promotion():
    client = FakeRegistry()

    changed = update_alias_pair(
        client,
        expected=(1, 2),
        desired=(2, 1),
    )

    assert changed is True

    assert client.aliases == {
        "champion": 2,
        "challenger": 1,
    }


def test_candidate_activation():
    client = FakeRegistry()

    update_alias_pair(
        client,
        expected=(1, 2),
        desired=(1, 4),
    )

    assert client.aliases == {
        "champion": 1,
        "challenger": 4,
    }


def test_alias_recovery():
    client = FakeRegistry(
        fail_alias="champion"
    )

    with pytest.raises(RuntimeError):
        update_alias_pair(
            client,
            expected=(1, 2),
            desired=(2, 1),
        )

    assert client.aliases == {
        "champion": 1,
        "challenger": 2,
    }


def test_stale_promotion_decision():
    client = FakeRegistry()

    with pytest.raises(RuntimeError):
        update_alias_pair(
            client,
            expected=(1, 3),
            desired=(3, 1),
        )


def test_blocked_promotion():
    result = apply_promotion({
        "should_promote": False,
        "reason": "Insufficient evaluation data.",
    })

    assert result is False