# Response schemas for historical prices and forecasts.
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

class Series(BaseModel):
    series_id: int
    province: str
    commodity: str
    category: str
    market_type: str
    unit: str | None

class PriceObservation(BaseModel):
    reporting_period: int
    reporting_date: date
    price: float | None

class PriceHistory(BaseModel):
    series: Series
    observations: list[PriceObservation]

class ForecastRun(BaseModel):
    run_id: int
    generated_at: datetime
    origin_period: int
    origin_date: date
    registry_name: str
    champion_version: int
    challenger_version: int
    dataset_sha256: str
    policy_version: str
    total_series: int
    eligible_series: int
    latest_reporting_date: date
    origin_is_latest: bool

class ForecastPoint(BaseModel):
    horizon: int
    target_reporting_period: int
    target_date: date | None
    champion_price: float
    challenger_price: float
    actual_price: float | None

class SeriesForecast(BaseModel):
    series: Series
    run: ForecastRun
    origin_price: float | None
    eligible: bool
    reason: Literal[
        "missing_actual_price",
        "features_not_ready",
        "sequence_not_ready"
    ] | None
    points: list[ForecastPoint]