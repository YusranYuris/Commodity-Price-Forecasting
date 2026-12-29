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

# Retrieve market prices, reporting coverage, and forecast availability.
def get_market_overview():
    with read_cursor() as cursor:
        try:
            latest_run = select_latest_run(cursor)

        except RecordNotFound:
            latest_run = None

        # Retrieve coverage for the seven most recent reporting periods.
        cursor.execute("""
            WITH recent_periods AS (
                SELECT
                    reporting_period,
                    reporting_date
                FROM forecasting.reporting_calendar
                ORDER BY reporting_period DESC
                LIMIT 7
            )
            SELECT
                c.reporting_period,
                c.reporting_date,
                COUNT(p.price) AS observed_prices
            FROM recent_periods c
            LEFT JOIN forecasting.price_observations p
                ON p.reporting_period = c.reporting_period
            GROUP BY
                c.reporting_period,
                c.reporting_date
            ORDER BY c.reporting_period
        """)

        recent_coverage = cursor.fetchall()

        latest = (
            recent_coverage[-1]
            if recent_coverage
            else None
        )

        previous = (
            recent_coverage[-2]
            if len(recent_coverage) >= 2
            else None
        )

        latest_period = (
            latest["reporting_period"] if latest else None
        )

        previous_period = (
            previous["reporting_period"] if previous else None
        )

        run_id = latest_run["run_id"] if latest_run else None

        # Retrieve current prices and the most recent actual observations.
        cursor.execute("""
            SELECT
                s.series_id,
                s.province,
                s.commodity,
                s.category,
                s.market_type,
                s.unit,

                p_latest.price AS latest_period_price,
                p_previous.price AS previous_period_price,

                last_price.price AS last_observed_price,
                last_price.reporting_date AS last_observed_date,

                CASE
                    WHEN p_latest.price IS NOT NULL
                        AND p_previous.price > 0
                    THEN (
                        p_latest.price / p_previous.price - 1
                    ) * 100.0
                    ELSE NULL
                END AS price_change_pct,

                fs.eligible AS forecast_eligible,
                fs.reason AS forecast_reason

            FROM forecasting.series s

            LEFT JOIN forecasting.price_observations p_latest
                ON p_latest.series_id = s.series_id
                AND p_latest.reporting_period = %s

            LEFT JOIN forecasting.price_observations p_previous
                ON p_previous.series_id = s.series_id
                AND p_previous.reporting_period = %s

            LEFT JOIN LATERAL (
                SELECT
                    p.price,
                    c.reporting_date
                FROM forecasting.price_observations p
                JOIN forecasting.reporting_calendar c
                    ON c.reporting_period = p.reporting_period
                WHERE p.series_id = s.series_id
                    AND p.price IS NOT NULL
                ORDER BY p.reporting_period DESC
                LIMIT 1
            ) last_price ON TRUE

            LEFT JOIN forecasting.forecast_series_status fs
                ON fs.series_id = s.series_id
                AND fs.run_id = %s

            ORDER BY s.commodity, s.province
        """, (
            latest_period,
            previous_period,
            run_id,
        ))

        prices = cursor.fetchall()

    return {
        "latest_reporting_date": (
            latest["reporting_date"] if latest else None
        ),
        "previous_reporting_date": (
            previous["reporting_date"] if previous else None
        ),
        "latest_run": latest_run,
        "recent_coverage": recent_coverage,
        "prices": prices,
    }

# Retrieve market prices, reporting coverage, and forecast availability.
def get_market_overview():
    with read_cursor() as cursor:
        try:
            latest_run = select_latest_run(cursor)

        except RecordNotFound:
            latest_run = None

        # Retrieve coverage for the seven most recent reporting periods.
        cursor.execute("""
            WITH recent_periods AS (
                SELECT
                    reporting_period,
                    reporting_date
                FROM forecasting.reporting_calendar
                ORDER BY reporting_period DESC
                LIMIT 7
            )
            SELECT
                c.reporting_period,
                c.reporting_date,
                COUNT(p.price) AS observed_prices
            FROM recent_periods c
            LEFT JOIN forecasting.price_observations p
                ON p.reporting_period = c.reporting_period
            GROUP BY
                c.reporting_period,
                c.reporting_date
            ORDER BY c.reporting_period
        """)

        recent_coverage = cursor.fetchall()

        latest = (
            recent_coverage[-1]
            if recent_coverage
            else None
        )

        previous = (
            recent_coverage[-2]
            if len(recent_coverage) >= 2
            else None
        )

        latest_period = (
            latest["reporting_period"] if latest else None
        )

        previous_period = (
            previous["reporting_period"] if previous else None
        )

        run_id = latest_run["run_id"] if latest_run else None

        # Retrieve current prices and the most recent actual observations.
        cursor.execute("""
            SELECT
                s.series_id,
                s.province,
                s.commodity,
                s.category,
                s.market_type,
                s.unit,

                p_latest.price AS latest_period_price,
                p_previous.price AS previous_period_price,

                last_price.price AS last_observed_price,
                last_price.reporting_date AS last_observed_date,

                CASE
                    WHEN p_latest.price IS NOT NULL
                        AND p_previous.price > 0
                    THEN (
                        p_latest.price / p_previous.price - 1
                    ) * 100.0
                    ELSE NULL
                END AS price_change_pct,

                fs.eligible AS forecast_eligible,
                fs.reason AS forecast_reason

            FROM forecasting.series s

            LEFT JOIN forecasting.price_observations p_latest
                ON p_latest.series_id = s.series_id
                AND p_latest.reporting_period = %s

            LEFT JOIN forecasting.price_observations p_previous
                ON p_previous.series_id = s.series_id
                AND p_previous.reporting_period = %s

            LEFT JOIN LATERAL (
                SELECT
                    p.price,
                    c.reporting_date
                FROM forecasting.price_observations p
                JOIN forecasting.reporting_calendar c
                    ON c.reporting_period = p.reporting_period
                WHERE p.series_id = s.series_id
                    AND p.price IS NOT NULL
                ORDER BY p.reporting_period DESC
                LIMIT 1
            ) last_price ON TRUE

            LEFT JOIN forecasting.forecast_series_status fs
                ON fs.series_id = s.series_id
                AND fs.run_id = %s

            ORDER BY s.commodity, s.province
        """, (
            latest_period,
            previous_period,
            run_id,
        ))

        prices = cursor.fetchall()

    return {
        "latest_reporting_date": (
            latest["reporting_date"] if latest else None
        ),
        "previous_reporting_date": (
            previous["reporting_date"] if previous else None
        ),
        "latest_run": latest_run,
        "recent_coverage": recent_coverage,
        "prices": prices,
    }