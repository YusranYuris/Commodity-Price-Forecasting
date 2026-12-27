-- Create the application schema separately from MLflow.

BEGIN;

CREATE SCHEMA IF NOT EXISTS forecasting;


-- Identify each provincial commodity price series.

CREATE TABLE forecasting.series (
    series_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    province TEXT NOT NULL,
    commodity TEXT NOT NULL,
    category TEXT NOT NULL,
    market_type TEXT NOT NULL,
    unit TEXT,

    UNIQUE (province, commodity, market_type),

    CHECK (market_type = 'pasar_tradisional'),
    CHECK (unit IN ('kg', 'liter'))
);


-- Map reporting periods to actual dates published by the source.

CREATE TABLE forecasting.reporting_calendar (
    reporting_period INTEGER PRIMARY KEY,

    reporting_date DATE NOT NULL UNIQUE,

    CHECK (reporting_period >= 0)
);


-- Store actual reported prices without imputing missing observations.

CREATE TABLE forecasting.price_observations (
    series_id INTEGER NOT NULL
        REFERENCES forecasting.series(series_id),

    reporting_period INTEGER NOT NULL
        REFERENCES forecasting.reporting_calendar(reporting_period),

    price DOUBLE PRECISION,

    first_observed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (series_id, reporting_period),

    CHECK (
        price IS NULL
        OR (
            price > 0
            AND price < 'Infinity'::DOUBLE PRECISION
        )
    ),

    CHECK (
        (price IS NULL) = (first_observed_at IS NULL)
    )
);


-- Record the dataset and model versions used for each inference run.

CREATE TABLE forecasting.forecast_runs (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    origin_period INTEGER NOT NULL
        REFERENCES forecasting.reporting_calendar(reporting_period),

    dataset_sha256 TEXT NOT NULL,

    registry_name TEXT NOT NULL,

    champion_version INTEGER NOT NULL,
    challenger_version INTEGER NOT NULL,

    policy_version TEXT NOT NULL,

    total_series INTEGER NOT NULL,
    eligible_series INTEGER NOT NULL,

    CHECK (dataset_sha256 ~ '^[a-f0-9]{64}$'),

    CHECK (champion_version > 0),
    CHECK (challenger_version > 0),
    CHECK (champion_version <> challenger_version),

    CHECK (total_series > 0),

    CHECK (
        eligible_series BETWEEN 0 AND total_series
    ),

    UNIQUE (
        dataset_sha256,
        origin_period,
        registry_name,
        champion_version,
        challenger_version,
        policy_version
    )
);


-- Record availability and exclusion reasons for every series.

CREATE TABLE forecasting.forecast_series_status (
    run_id BIGINT NOT NULL
        REFERENCES forecasting.forecast_runs(run_id),

    series_id INTEGER NOT NULL
        REFERENCES forecasting.series(series_id),

    origin_price DOUBLE PRECISION,

    eligible BOOLEAN NOT NULL,
    reason TEXT,

    PRIMARY KEY (run_id, series_id),

    CHECK (
        origin_price IS NULL
        OR (
            origin_price > 0
            AND origin_price < 'Infinity'::DOUBLE PRECISION
        )
    ),

    CHECK (
        (
            eligible = TRUE
            AND reason IS NULL
            AND origin_price IS NOT NULL
        )
        OR
        (
            eligible = FALSE
            AND reason IS NOT NULL
            AND reason IN (
                'missing_actual_price',
                'features_not_ready',
                'sequence_not_ready'
            )
        )
    )
);


-- Store both model predictions for each forecast horizon.

CREATE TABLE forecasting.forecast_points (
    run_id BIGINT NOT NULL,
    series_id INTEGER NOT NULL,

    horizon SMALLINT NOT NULL,

    champion_price DOUBLE PRECISION NOT NULL,
    challenger_price DOUBLE PRECISION NOT NULL,

    PRIMARY KEY (run_id, series_id, horizon),

    FOREIGN KEY (run_id, series_id)
        REFERENCES forecasting.forecast_series_status (
            run_id,
            series_id
        ),

    CHECK (horizon BETWEEN 1 AND 7),

    CHECK (
        champion_price > 0
        AND champion_price < 'Infinity'::DOUBLE PRECISION
    ),

    CHECK (
        challenger_price > 0
        AND challenger_price < 'Infinity'::DOUBLE PRECISION
    )
);


-- Support reporting-date queries and latest forecast lookup.

CREATE INDEX idx_price_observations_period
ON forecasting.price_observations (reporting_period);

CREATE INDEX idx_forecast_runs_origin
ON forecasting.forecast_runs (
    origin_period DESC,
    generated_at DESC
);


-- Keep the application schema private.
-- Dedicated database roles will be configured separately.

REVOKE ALL ON SCHEMA forecasting
FROM PUBLIC, anon, authenticated, service_role;

REVOKE ALL ON ALL TABLES IN SCHEMA forecasting
FROM PUBLIC, anon, authenticated, service_role;

REVOKE ALL ON ALL SEQUENCES IN SCHEMA forecasting
FROM PUBLIC, anon, authenticated, service_role;

COMMIT;