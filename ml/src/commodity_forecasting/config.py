# Shared series keys, feature definitions, and date ranges for the forecasting pipelines.
MARKET_TYPE = "pasar_tradisional"

HISTORICAL_START_DATE = "2023-12-22"
HISTORICAL_END_DATE = "2026-12-22"

GROUP_KEYS = ["province", "commodity", "market_type"]
KEY_COLUMNS = GROUP_KEYS + ["date"]

MAX_FFILL_PERIODS = 3
ANOMALY_THRESHOLD = 30

COMMODITY_CATEGORIES = {
    "bawang_merah": "bawang_merah",
    "bawang_putih": "bawang_putih",
    "beras_kualitas_bawah_1": "beras",
    "beras_kualitas_bawah_2": "beras",
    "beras_kualitas_medium_1": "beras",
    "beras_kualitas_medium_2": "beras",
    "beras_kualitas_super_1": "beras",
    "beras_kualitas_super_2": "beras",
    "cabai_merah_besar": "cabai_merah",
    "cabai_merah_keriting": "cabai_merah",
    "cabai_rawit_hijau": "cabai_rawit",
    "cabai_rawit_merah": "cabai_rawit",
    "daging_ayam": "daging_ayam",
    "daging_sapi_kualitas_1": "daging_sapi",
    "daging_sapi_kualitas_2": "daging_sapi",
    "gula_pasir_kualitas_premium": "gula_pasir",
    "gula_pasir_lokal": "gula_pasir",
    "minyak_goreng_curah": "minyak_goreng",
    "minyak_goreng_kemasan_bermerk_1": "minyak_goreng",
    "minyak_goreng_kemasan_bermerk_2": "minyak_goreng",
    "telur_ayam": "telur_ayam"
}

HORIZONS = list(range(1, 8))

CATEGORICAL_FEATURES = [
    "province",
    "commodity",
    "category",
]

CALENDAR_FEATURES = [
    "day_of_week",
    "day_of_month",
    "month",
    "week_of_year",
]

LAG_PERIODS = [1, 3, 5, 10, 20]

LAG_FEATURES = [
    f"lag_{period}" for period in LAG_PERIODS
]

ROLLING_FEATURES = [
    "rolling_mean_5",
    "rolling_mean_10",
    "rolling_mean_20",
    "rolling_std_5",
    "rolling_std_20",
    "rolling_min_5",
    "rolling_max_5",
    "rolling_min_20",
    "rolling_max_20",
]

CHANGE_PERIODS = [1, 5, 20]

MOMENTUM_FEATURES = [
    f"price_change_pct_{period}"
    for period in CHANGE_PERIODS
]

QUALITY_FEATURES = [
    "price_is_imputed",
    "periods_since_observed",
    "observed_count_5",
    "observed_count_20",
]

NUMERICAL_FEATURES = (
    CALENDAR_FEATURES
    + ["price_t"]
    + LAG_FEATURES
    + ROLLING_FEATURES
    + MOMENTUM_FEATURES
    + QUALITY_FEATURES
)

FEATURE_COLUMNS = (
    CATEGORICAL_FEATURES + NUMERICAL_FEATURES
)

METADATA_COLUMNS = [
    "date",
    "market_type",
    "unit",
    "price",
    "source_file",
    "history_status",
    "last_observed_date",
    "reporting_period",
    "feature_ready",
]

TARGET_COLUMNS = [
    column
    for horizon in HORIZONS
    for column in [
        f"target_date_h{horizon}",
        f"target_price_h{horizon}",
    ]
]

SPLIT_COLUMNS = [
    f"split_h{horizon}" for horizon in HORIZONS
]

MIN_OBSERVED_COUNT_20 = 16

# Use fixed date ranges so training and evaluation use the same historical cutoffs.
SPLIT_PERIODS = {
    "train": ["2023-12-22", "2025-12-31"],
    "validation": ["2026-01-01", "2026-06-30"],
    "test": ["2026-07-01", "2026-12-22"],
}