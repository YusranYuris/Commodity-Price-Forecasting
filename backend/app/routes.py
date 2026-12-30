# REST API routes for the forecasting dashboard.
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from app import repository, monitoring_repository
from app.schemas import (
    Series,
    PriceHistory,
    ForecastRun,
    SeriesForecast,
    MarketOverview,
    ModelMonitoring
)

router = APIRouter(prefix="/api/v1")

SeriesId = Annotated[int, Path(ge=1, le=2147483647)]
HistoryPeriods = Annotated[int, Query(ge=1, le=1000)]

@router.get(
    "/series",
    response_model=list[Series],
    tags=["Series"],
)
def list_series():
    return repository.list_series()

@router.get(
    "/series/{series_id}/history",
    response_model=PriceHistory,
    tags=["Series"],
)
def get_price_history(
    series_id: SeriesId,
    periods: HistoryPeriods = 90,
):
    try:
        return  repository.get_price_history(series_id, periods)

    except repository.RecordNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from None

@router.get(
    "/forecast-runs/latest",
    response_model=ForecastRun,
    tags=["Forecasts"],
)
def get_latest_run():
    try:
        return repository.get_latest_run()

    except repository.RecordNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from None

@router.get(
    "/series/{series_id}/forecast",
    response_model=SeriesForecast,
    tags=["Forecasts"],
)
def get_series_forecast(series_id: SeriesId):
    try:
        return repository.get_series_forecast(series_id)

    except repository.RecordNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from None

@router.get(
    "/overview",
    response_model=MarketOverview,
    tags=["Overview"],
)
def get_market_overview():
    return repository.get_market_overview()

@router.get(
    "/monitoring",
    response_model=ModelMonitoring,
    tags=["Monitoring"],
)
def get_model_monitoring():
    return monitoring_repository.get_model_monitoring()