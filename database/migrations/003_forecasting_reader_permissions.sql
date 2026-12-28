BEGIN;

CREATE ROLE forecasting_reader
    WITH NOLOGIN NOCREATEDB NOCREATEROLE;

GRANT CONNECT ON DATABASE postgres TO forecasting_reader;

GRANT USAGE ON SCHEMA forecasting TO forecasting_reader;

GRANT SELECT ON
    forecasting.series,
    forecasting.reporting_calendar,
    forecasting.price_observations,
    forecasting.forecast_runs,
    forecasting.forecast_series_status,
    forecasting.forecast_points
TO forecasting_reader;

COMMIT;