# Database queries for the forecasting API.
from contextlib import contextmanager

from psycopg2.extras import RealDictCursor

from app.database import connect_database


class RecordNotFound(Exception):
    pass


# Reuse a dictionary cursor for read-only queries.
@contextmanager
def read_cursor():
    with connect_database() as connection:
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
            )
            yield cursor


# Retrieve a single forecasting series.
def select_series(cursor, series_id: int):
    cursor.execute("""
        SELECT
            series_id,
            province,
            commodity,
            category,
            market_type,
            unit
        FROM forecasting.series
        WHERE series_id = %s
    """, (series_id,))

    series = cursor.fetchone()

    if series is None:
        raise RecordNotFound("Forecasting series not found.")

    return series


# Retrieve all available province and commodity combinations.
def list_series():
    with read_cursor() as cursor:
        cursor.execute("""
            SELECT
                series_id,
                province,
                commodity,
                category,
                market_type,
                unit
            FROM forecasting.series
            ORDER BY commodity, province
        """)

        return cursor.fetchall()


# Retrieve recent historical prices in chronological order.
def get_price_history(series_id: int, periods: int):
    with read_cursor() as cursor:
        series = select_series(cursor, series_id)

        cursor.execute("""
            SELECT
                p.reporting_period,
                c.reporting_date,
                p.price
            FROM forecasting.price_observations p
            JOIN forecasting.reporting_calendar c
                ON p.reporting_period = c.reporting_period
            WHERE p.series_id = %s
            ORDER BY p.reporting_period DESC
            LIMIT %s
        """, (series_id, periods))

        observations = cursor.fetchall()

    return {
        "series": series,
        "observations": observations[::-1],
    }


# Select the latest published forecast run.
def select_latest_run(cursor):
    cursor.execute("""
        SELECT
            r.run_id,
            r.generated_at,
            r.origin_period,
            c.reporting_date AS origin_date,
            r.registry_name,
            r.champion_version,
            r.challenger_version,
            r.dataset_sha256,
            r.policy_version,
            r.total_series,
            r.eligible_series,
            latest.reporting_date AS latest_reporting_date,
            (
                r.origin_period = latest.reporting_period
            ) AS origin_is_latest
        FROM forecasting.forecast_runs r
        JOIN forecasting.reporting_calendar c
            ON r.origin_period = c.reporting_period
        CROSS JOIN (
            SELECT reporting_period, reporting_date
            FROM forecasting.reporting_calendar
            ORDER BY reporting_period DESC
            LIMIT 1
        ) latest
        ORDER BY
            r.origin_period DESC,
            r.generated_at DESC,
            r.run_id DESC
        LIMIT 1
    """)

    run = cursor.fetchone()

    if run is None:
        raise RecordNotFound("No forecast run has been published.")

    return run


def get_latest_run():
    with read_cursor() as cursor:
        return select_latest_run(cursor)


# Retrieve eligibility status and predictions from the latest run.
def get_series_forecast(series_id: int):
    with read_cursor() as cursor:
        series = select_series(cursor, series_id)
        run = select_latest_run(cursor)

        cursor.execute("""
            SELECT
                origin_price,
                eligible,
                reason
            FROM forecasting.forecast_series_status
            WHERE run_id = %s
              AND series_id = %s
        """, (run["run_id"], series_id))

        status = cursor.fetchone()

        if status is None:
            raise RecordNotFound(
                "Series is not included in the latest forecast run."
            )

        points = []

        if status["eligible"]:
            cursor.execute("""
                SELECT
                    p.horizon,
                    r.origin_period + p.horizon
                        AS target_reporting_period,
                    c.reporting_date AS target_date,
                    p.champion_price,
                    p.challenger_price,
                    a.price AS actual_price
                FROM forecasting.forecast_points p
                JOIN forecasting.forecast_runs r
                    ON p.run_id = r.run_id
                LEFT JOIN forecasting.reporting_calendar c
                    ON c.reporting_period = r.origin_period + p.horizon
                LEFT JOIN forecasting.price_observations a
                    ON a.series_id = p.series_id
                    AND a.reporting_period = c.reporting_period
                WHERE p.run_id = %s
                  AND p.series_id = %s
                ORDER BY p.horizon
            """, (run["run_id"], series_id))

            points = cursor.fetchall()

    return {
        "series": series,
        "run": run,
        "origin_price": status["origin_price"],
        "eligible": status["eligible"],
        "reason": status["reason"],
        "points": points,
    }