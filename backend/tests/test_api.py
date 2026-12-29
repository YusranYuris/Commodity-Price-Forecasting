# Automated tests for the forecasting API.
from contextlib import contextmanager
from unittest.mock import MagicMock

import psycopg2
import pytest

from fastapi.testclient import TestClient

from app import main, repository

# Sample records used during API tests
SERIES = {
    "series_id": 1,
    "province": "Jawa Tengah",
    "commodity": "bawang_merah",
    "category": "bawang_merah",
    "market_type": "pasar_tradisional",
    "unit": "kg",
}

RUN = {
    "run_id": 1,
    "generated_at": "2026-12-24T08:00:00Z",
    "origin_period": 100,
    "origin_date": "2026-12-24",
    "registry_name": "commodity-price-forecasting",
    "champion_version": 1,
    "challenger_version": 2,
    "dataset_sha256": "a" * 64,
    "policy_version": "test-policy",
    "total_series": 2,
    "eligible_series": 1,
    "latest_reporting_date": "2026-12-24",
    "origin_is_latest": True,
}

# Provide a test client without starting Uvicorn
@pytest.fixture
def client():
    with TestClient(main.app) as test_client:
        yield test_client

# Prevent tests from accessing the real database
@pytest.fixture(autouse=True)
def block_database(monkeypatch):
    def unexpected_connection():
        pytest.fail("Automated tests must not access the real database.")

    monkeypatch.setattr(
        repository, "connect_database", unexpected_connection
    )
    monkeypatch.setattr(
        main, "connect_database", unexpected_connection
    )

def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_database_health(client, monkeypatch):
    connection = MagicMock()

    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (1,)

    @contextmanager
    def mock_connection():
        yield connection

    monkeypatch.setattr(main, "connect_database", mock_connection)

    response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"

    cursor.execute.assert_called_once_with("SELECT 1")

def test_database_health_failure(client, monkeypatch):
    def mock_connection():
        raise psycopg2.OperationalError("Connection failed")

    monkeypatch.setattr(main, "connect_database", mock_connection)

    response = client.get("/health/db")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database unavailable"


def test_list_series(client, monkeypatch):
    monkeypatch.setattr(
        repository,
        "list_series",
        lambda: [SERIES],
    )

    response = client.get("/api/v1/series")

    assert response.status_code == 200
    assert response.json() == [SERIES]


@pytest.mark.parametrize(
    "query, expected_periods",
    [
        ("", 90),
        ("?periods=30", 30),
    ],
)
def test_price_history(client, monkeypatch, query, expected_periods):
    def mock_history(series_id, periods):
        assert series_id == 1
        assert periods == expected_periods

        return {
            "series": SERIES,
            "observations": [
                {
                    "reporting_period": 100,
                    "reporting_date": "2026-12-24",
                    "price": 35000.0,
                }
            ],
        }

    monkeypatch.setattr(
        repository, "get_price_history", mock_history
    )

    response = client.get(
        f"/api/v1/series/1/history{query}"
    )

    assert response.status_code == 200
    assert response.json()["observations"][0]["price"] == 35000.0


def test_latest_forecast_run(client, monkeypatch):
    monkeypatch.setattr(
        repository,
        "get_latest_run",
        lambda: RUN,
    )

    response = client.get("/api/v1/forecast-runs/latest")

    assert response.status_code == 200
    assert response.json()["champion_version"] == 1
    assert response.json()["challenger_version"] == 2


@pytest.mark.parametrize("eligible", [True, False])
def test_series_forecast(client, monkeypatch, eligible):
    points = [
        {
            "horizon": horizon,
            "target_reporting_period": 100 + horizon,
            "target_date": None,
            "champion_price": 35000.0,
            "challenger_price": 35000.0 + horizon * 100,
            "actual_price": None,
        }
        for horizon in range(1, 8)
    ] if eligible else []

    def mock_forecast(series_id):
        assert series_id == 1

        return {
            "series": SERIES,
            "run": RUN,
            "origin_price": 35000.0 if eligible else None,
            "eligible": eligible,
            "reason": None if eligible else "missing_actual_price",
            "points": points,
        }

    monkeypatch.setattr(
        repository, "get_series_forecast", mock_forecast
    )

    response = client.get("/api/v1/series/1/forecast")
    body = response.json()

    assert response.status_code == 200
    assert body["eligible"] == eligible

    if eligible:
        assert len(body["points"]) == 7
        assert body["reason"] is None

        assert [
            point["horizon"] for point in body["points"]
        ] == list(range(1, 8))

    else:
        assert body["points"] == []
        assert body["reason"] == "missing_actual_price"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/series/0/history",
        "/api/v1/series/abc/history",
        "/api/v1/series/2147483648/history",
        "/api/v1/series/1/history?periods=0",
        "/api/v1/series/1/history?periods=1001",
    ],
)
def test_invalid_parameters(client, path):
    response = client.get(path)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "path, method_name",
    [
        (
            "/api/v1/series/999/history",
            "get_price_history",
        ),
        (
            "/api/v1/series/999/forecast",
            "get_series_forecast",
        ),
        (
            "/api/v1/forecast-runs/latest",
            "get_latest_run",
        ),
    ],
)
def test_record_not_found(client, monkeypatch, path, method_name):
    def mock_not_found(*args, **kwargs):
        raise repository.RecordNotFound("Record not found.")

    monkeypatch.setattr(
        repository, method_name, mock_not_found
    )

    response = client.get(path)

    assert response.status_code == 404
    assert response.json()["detail"] == "Record not found."


def test_method_not_allowed(client):
    response = client.post("/api/v1/series")

    assert response.status_code == 405


def test_database_connection_error(client, monkeypatch):
    def mock_error():
        raise psycopg2.OperationalError("Connection failed")

    monkeypatch.setattr(
        repository, "list_series", mock_error
    )

    response = client.get("/api/v1/series")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database unavailable"

def test_version(client, monkeypatch):
    monkeypatch.setenv("APP_GIT_SHA", "test-commit")

    response = client.get("/version")

    assert response.status_code == 200
    assert response.json()["version"] == main.app.version
    assert response.json()["commit"] == "test-commit"

@pytest.mark.parametrize("has_run", [True, False])
def test_market_overview(client, monkeypatch, has_run):
    overview = {
        "latest_reporting_date": "2026-12-24",
        "previous_reporting_date": "2026-12-23",
        "latest_run": RUN if has_run else None,
        "recent_coverage": [
            {
                "reporting_period": 99,
                "reporting_date": "2026-12-23",
                "observed_prices": 2,
            },
            {
                "reporting_period": 100,
                "reporting_date": "2026-12-24",
                "observed_prices": 1,
            },
        ],
        "prices": [
            {
                **SERIES,
                "latest_period_price": 21000.0,
                "previous_period_price": 20000.0,
                "last_observed_price": 21000.0,
                "last_observed_date": "2026-12-24",
                "price_change_pct": 5.0,
                "forecast_eligible": True if has_run else None,
                "forecast_reason": None,
            },
            {
                **SERIES,
                "series_id": 2,
                "province": "Jawa Timur",
                "latest_period_price": None,
                "previous_period_price": 20000.0,
                "last_observed_price": 20000.0,
                "last_observed_date": "2026-12-23",
                "price_change_pct": None,
                "forecast_eligible": False if has_run else None,
                "forecast_reason": (
                    "missing_actual_price" if has_run else None
                ),
            },
        ],
    }

    monkeypatch.setattr(
        repository,
        "get_market_overview",
        lambda: overview,
    )

    response = client.get("/api/v1/overview")
    body = response.json()

    assert response.status_code == 200
    assert len(body["prices"]) == 2
    assert len(body["recent_coverage"]) == 2

    assert body["prices"][0]["price_change_pct"] == 5.0

    missing_price = body["prices"][1]

    assert missing_price["latest_period_price"] is None
    assert missing_price["price_change_pct"] is None
    assert missing_price["last_observed_price"] == 20000.0
    assert missing_price["last_observed_date"] == "2026-12-23"

    if has_run:
        assert body["latest_run"]["run_id"] == 1
        assert missing_price["forecast_eligible"] is False

    else:
        assert body["latest_run"] is None
        assert missing_price["forecast_eligible"] is None


def test_market_overview_database_error(client, monkeypatch):
    def mock_error():
        raise psycopg2.OperationalError("Connection failed")

    monkeypatch.setattr(
        repository,
        "get_market_overview",
        mock_error,
    )

    response = client.get("/api/v1/overview")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database unavailable"