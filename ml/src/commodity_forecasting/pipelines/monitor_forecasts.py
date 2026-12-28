# Monitor forecast accuracy against newly observed prices.

import argparse

import pandas as pd
from psycopg2.extras import RealDictCursor

from commodity_forecasting.database import connect_database


RUN_QUERY = """
    SELECT
        r.run_id,
        c.reporting_date AS origin_date,
        r.champion_version,
        r.challenger_version,
        r.total_series,
        r.eligible_series,
        ROUND(
            100.0 * r.eligible_series / r.total_series, 2
        ) AS coverage_pct
    FROM forecasting.forecast_runs r
    JOIN forecasting.reporting_calendar c
        ON c.reporting_period = r.origin_period
    ORDER BY r.generated_at DESC, r.run_id DESC
    LIMIT %s
"""


METRICS_QUERY = """
    WITH matched AS (
        SELECT
            p.run_id,
            p.horizon,
            p.champion_price,
            p.challenger_price,
            a.price AS actual_price,

            CASE
                WHEN c.reporting_period IS NULL
                    THEN 'pending_period'

                WHEN c.reporting_date <=
                    (r.generated_at AT TIME ZONE 'Asia/Jakarta')::date
                    THEN 'not_prospective'

                WHEN a.price IS NULL
                    THEN 'missing_actual'

                WHEN a.first_observed_at <= r.generated_at
                    THEN 'not_prospective'

                ELSE 'evaluated'
            END AS status

        FROM forecasting.forecast_points p

        JOIN forecasting.forecast_runs r
            ON r.run_id = p.run_id

        LEFT JOIN forecasting.reporting_calendar c
            ON c.reporting_period = r.origin_period + p.horizon

        LEFT JOIN forecasting.price_observations a
            ON a.series_id = p.series_id
            AND a.reporting_period = c.reporting_period

        WHERE p.run_id = ANY(%s)
    )

    SELECT
        run_id,
        horizon,

        COUNT(*) AS total_points,

        COUNT(*) FILTER (
            WHERE status = 'pending_period'
        ) AS pending_period,

        COUNT(*) FILTER (
            WHERE status = 'missing_actual'
        ) AS missing_actual,

        COUNT(*) FILTER (
            WHERE status = 'not_prospective'
        ) AS not_prospective,

        COUNT(*) FILTER (
            WHERE status = 'evaluated'
        ) AS evaluated,

        AVG(ABS(champion_price - actual_price))
            FILTER (WHERE status = 'evaluated')
            AS champion_mae,

        AVG(ABS(challenger_price - actual_price))
            FILTER (WHERE status = 'evaluated')
            AS challenger_mae,

        SQRT(
            AVG(POWER(champion_price - actual_price, 2))
                FILTER (WHERE status = 'evaluated')
        ) AS champion_rmse,

        SQRT(
            AVG(POWER(challenger_price - actual_price, 2))
                FILTER (WHERE status = 'evaluated')
        ) AS challenger_rmse,

        AVG(
            ABS(champion_price - actual_price)
                / NULLIF(actual_price, 0) * 100
        ) FILTER (WHERE status = 'evaluated')
            AS champion_mape,

        AVG(
            ABS(challenger_price - actual_price)
                / NULLIF(actual_price, 0) * 100
        ) FILTER (WHERE status = 'evaluated')
            AS challenger_mape

    FROM matched

    GROUP BY run_id, horizon
    ORDER BY run_id DESC, horizon
"""


# Retrieve monitoring data without modifying the database.
def load_monitoring_data(run_limit):
    with connect_database() as connection:
        with connection.cursor(
            cursor_factory=RealDictCursor
        ) as cursor:

            cursor.execute(
                "SET TRANSACTION ISOLATION LEVEL "
                "REPEATABLE READ, READ ONLY"
            )

            cursor.execute(RUN_QUERY, (run_limit,))
            runs = pd.DataFrame(cursor.fetchall())

            if runs.empty:
                return runs, pd.DataFrame()

            run_ids = [
                int(run_id) for run_id in runs["run_id"]
            ]

            cursor.execute(METRICS_QUERY, (run_ids,))
            metrics = pd.DataFrame(cursor.fetchall())

    return runs, metrics


# Display a consistent monitoring report.
def print_report(title, data):
    print(f"\n{title}")
    print("=" * 90)

    if data.empty:
        print("No records available.")
        return

    print(
        data.to_string(
            index=False,
            na_rep="N/A",
            float_format=lambda value: f"{value:,.3f}",
        )
    )


# Summarize coverage and observed forecasting performance.
def main():
    parser = argparse.ArgumentParser(
        description="Monitor deployed forecasting models."
    )

    parser.add_argument(
        "--runs",
        type=int,
        default=10,
        help="Number of recent forecast runs to evaluate.",
    )

    args = parser.parse_args()

    if args.runs < 1:
        parser.error("--runs must be at least 1.")

    runs, metrics = load_monitoring_data(args.runs)

    print_report("FORECAST RUN COVERAGE", runs)

    if metrics.empty:
        print("\nNo forecast points available.")
        return

    counts = [
        "run_id",
        "horizon",
        "total_points",
        "pending_period",
        "missing_actual",
        "not_prospective",
        "evaluated",
    ]

    print_report(
        "ACTUAL PRICE AVAILABILITY",
        metrics[counts],
    )

    evaluated = metrics[
        metrics["evaluated"] > 0
    ].copy()

    if evaluated.empty:
        print("\nPERFORMANCE MONITORING")
        print("=" * 90)
        print("Waiting for eligible actual observations.")
        print("Forecast accuracy cannot be calculated yet.")
        return

    evaluated["improvement_pct"] = (
        (
            evaluated["champion_mae"]
            - evaluated["challenger_mae"]
        )
        / evaluated["champion_mae"].where(
            evaluated["champion_mae"] > 0
        )
        * 100
    )

    performance_columns = [
        "run_id",
        "horizon",
        "evaluated",
        "champion_mae",
        "challenger_mae",
        "champion_rmse",
        "challenger_rmse",
        "champion_mape",
        "challenger_mape",
        "improvement_pct",
    ]

    print_report(
        "CHAMPION VS CHALLENGER PERFORMANCE",
        evaluated[performance_columns],
    )


if __name__ == "__main__":
    main()