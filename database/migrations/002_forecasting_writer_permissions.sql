-- Create a restricted role for the forecasting pipelines.

BEGIN;

CREATE ROLE forecasting_writer
WITH NOLOGIN NOCREATEDB NOCREATEROLE;

GRANT CONNECT, TEMPORARY
ON DATABASE postgres
TO forecasting_writer;

GRANT USAGE
ON SCHEMA forecasting
TO forecasting_writer;

GRANT SELECT
ON ALL TABLES IN SCHEMA forecasting
TO forecasting_writer;

GRANT INSERT
ON forecasting.series,
   forecasting.reporting_calendar,
   forecasting.price_observations,
   forecasting.forecast_runs,
   forecasting.forecast_series_status,
   forecasting.forecast_points
TO forecasting_writer;

GRANT UPDATE (price, first_observed_at, updated_at)
ON forecasting.price_observations
TO forecasting_writer;

GRANT USAGE, SELECT
ON ALL SEQUENCES IN SCHEMA forecasting
TO forecasting_writer;

COMMIT;