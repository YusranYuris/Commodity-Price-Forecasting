import pytest
from fastapi.testclient import TestClient

from app import monitoring_repository
from app.main import app


def make_counts(window, counts):
    return {
        "series_id": 1,
        "window_name": window,
        "no_change": counts[0],
        "small_change": counts[1],
        "moderate_change": counts[2],
        "large_change": counts[3],
    }


def test_stable_drift():
    rows = [
        make_counts("reference", [30, 0, 0, 0]),
        make_counts("recent", [7, 0, 0, 0]),
    ]

    result = monitoring_repository.calculate_drift(
        rows,
        quality_ok=True,
    )

    assert result["psi"] == pytest.approx(0.0)
    assert result["status"] == "STABLE"
    assert result["comparable_series"] == 1
    assert result["provisional"] is False


def test_significant_drift():
    rows = [
        make_counts("reference", [30, 0, 0, 0]),
        make_counts("recent", [0, 0, 0, 7]),
    ]

    result = monitoring_repository.calculate_drift(
        rows,
        quality_ok=False,
    )

    assert result["psi"] >= 0.25
    assert result["status"] == "SIGNIFICANT SHIFT"
    assert result["provisional"] is True


def test_insufficient_drift_data():
    rows = [
        make_counts("reference", [10, 0, 0, 0]),
        make_counts("recent", [7, 0, 0, 0]),
    ]

    result = monitoring_repository.calculate_drift(
        rows,
        quality_ok=True,
    )

    assert result["psi"] is None
    assert result["status"] == "INSUFFICIENT DATA"
    assert result["comparison"] == []


def test_monitoring_endpoint(monkeypatch):
    payload = {
        "latest_run": None,
        "runs": [],
        "metrics": [],
        "data_quality": {
            "quality_ok": False,
            "minimum_coverage_pct": 90.0,
            "recent_coverage": [],
            "commodity_coverage": [],
        },
        "drift": {
            "psi": None,
            "status": "INSUFFICIENT DATA",
            "comparable_series": 0,
            "provisional": False,
            "comparison": [],
        },
    }

    monkeypatch.setattr(
        monitoring_repository,
        "get_model_monitoring",
        lambda: payload,
    )

    client = TestClient(app)

    response = client.get("/api/v1/monitoring")

    assert response.status_code == 200
    assert response.json() == payload