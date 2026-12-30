# Retrieve forecast performance, data quality, and price drift.

from math import log

from app import repository


REFERENCE_PERIODS = 30
RECENT_PERIODS = 7
MIN_COVERAGE_PCT = 90.0
RUN_LIMIT = 10

BANDS = (
    ("No change", "no_change"),
    ("0-1%", "small_change"),
    ("1-5%", "moderate_change"),
    (">5%", "large_change"),
)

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
    ORDER BY
        r.origin_period DESC,
        r.generated_at DESC,
        r.run_id DESC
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

COVERAGE_QUERY = """
    WITH recent_calendar AS (
        SELECT reporting_period, reporting_date
        FROM forecasting.reporting_calendar
        ORDER BY reporting_period DESC
        LIMIT %s
    )

    SELECT
        c.reporting_date,
        COUNT(*) AS total_series,
        COUNT(p.price) AS observed_prices,
        COUNT(*) - COUNT(p.price) AS missing_prices,
        ROUND(
            100.0 * COUNT(p.price) / COUNT(*), 2
        ) AS coverage_pct

    FROM recent_calendar c
    CROSS JOIN forecasting.series s

    LEFT JOIN forecasting.price_observations p
        ON p.reporting_period = c.reporting_period
        AND p.series_id = s.series_id

    GROUP BY c.reporting_date
    ORDER BY c.reporting_date
"""


COMMODITY_COVERAGE_QUERY = """
    WITH latest_period AS (
        SELECT reporting_period
        FROM forecasting.reporting_calendar
        ORDER BY reporting_period DESC
        LIMIT 1
    )

    SELECT
        s.commodity,
        COUNT(*) AS total_series,
        COUNT(p.price) AS observed_prices,
        COUNT(*) - COUNT(p.price) AS missing_prices,
        ROUND(
            100.0 * COUNT(p.price) / COUNT(*), 2
        ) AS coverage_pct

    FROM forecasting.series s
    CROSS JOIN latest_period c

    LEFT JOIN forecasting.price_observations p
        ON p.reporting_period = c.reporting_period
        AND p.series_id = s.series_id

    GROUP BY s.commodity
    ORDER BY coverage_pct, s.commodity
"""

DRIFT_COUNTS_QUERY = """
    WITH calendar AS (
        SELECT reporting_period
        FROM forecasting.reporting_calendar
        ORDER BY reporting_period DESC
        LIMIT %s
    ),

    ranked AS (
        SELECT
            reporting_period,
            ROW_NUMBER() OVER (
                ORDER BY reporting_period DESC
            ) AS period_rank
        FROM calendar
    ),

    changes AS (
        SELECT
            p.series_id,

            CASE
                WHEN c.period_rank <= %s
                    THEN 'recent'
                ELSE 'reference'
            END AS window_name,

            ABS(
                p.price::double precision
                / previous.price::double precision - 1
            ) * 100 AS change_pct

        FROM ranked c

        JOIN forecasting.price_observations p
            ON p.reporting_period = c.reporting_period

        JOIN forecasting.price_observations previous
            ON previous.series_id = p.series_id
            AND previous.reporting_period = p.reporting_period - 1

        JOIN calendar previous_period
            ON previous_period.reporting_period =
                previous.reporting_period

        WHERE c.period_rank <= %s
          AND (SELECT COUNT(*) FROM calendar) >= %s
          AND p.price IS NOT NULL
          AND previous.price > 0
    )

    SELECT
        series_id,
        window_name,

        COUNT(*) FILTER (
            WHERE change_pct = 0
        ) AS no_change,

        COUNT(*) FILTER (
            WHERE change_pct > 0 AND change_pct <= 1
        ) AS small_change,

        COUNT(*) FILTER (
            WHERE change_pct > 1 AND change_pct <= 5
        ) AS moderate_change,

        COUNT(*) FILTER (
            WHERE change_pct > 5
        ) AS large_change

    FROM changes
    GROUP BY series_id, window_name
"""

# Give each comparable series equal weight.
def get_distribution(groups, comparable):
    distribution = [
        sum(
            groups[series_id][index]
            / sum(groups[series_id])
            for series_id in comparable
        ) / len(comparable)
        for index in range(len(BANDS))
    ]

    distribution = [
        max(value, 1e-6)
        for value in distribution
    ]

    total = sum(distribution)

    return [
        value / total
        for value in distribution
    ]


# Compare reference and recent price-change distributions.
def calculate_drift(rows, quality_ok: bool):
    groups = {
        "reference": {},
        "recent": {},
    }

    for row in rows:
        groups[row["window_name"]][row["series_id"]] = [
            row[column]
            for _, column in BANDS
        ]

    reference = groups["reference"]
    recent = groups["recent"]

    comparable = [
        series_id
        for series_id in sorted(reference.keys() & recent.keys())
        if sum(reference[series_id]) >= 15
        and sum(recent[series_id]) >= 4
    ]

    if not comparable:
        return {
            "psi": None,
            "status": "INSUFFICIENT DATA",
            "comparable_series": 0,
            "provisional": False,
            "comparison": [],
        }

    reference_dist = get_distribution(
        reference,
        comparable,
    )

    recent_dist = get_distribution(
        recent,
        comparable,
    )

    psi = sum(
        (recent_value - reference_value)
        * log(recent_value / reference_value)
        for reference_value, recent_value
        in zip(reference_dist, recent_dist)
    )

    if psi >= 0.25:
        status = "SIGNIFICANT SHIFT"

    elif psi >= 0.10:
        status = "WARNING"

    else:
        status = "STABLE"

    comparison = [
        {
            "change_band": band,
            "reference_pct": reference_dist[index] * 100,
            "recent_pct": recent_dist[index] * 100,
        }
        for index, (band, _) in enumerate(BANDS)
    ]

    return {
        "psi": psi,
        "status": status,
        "comparable_series": len(comparable),
        "provisional": not quality_ok,
        "comparison": comparison,
    }

# Retrieve monitoring information within one database snapshot.
def get_model_monitoring():
    with repository.read_cursor() as cursor:

        try:
            latest_run = repository.select_latest_run(cursor)

        except repository.RecordNotFound:
            latest_run = None

        cursor.execute(RUN_QUERY, (RUN_LIMIT,))
        runs = cursor.fetchall()

        metrics = []

        if runs:
            run_ids = [
                run["run_id"]
                for run in runs
            ]

            cursor.execute(METRICS_QUERY, (run_ids,))
            metrics = cursor.fetchall()

        cursor.execute(
            COVERAGE_QUERY,
            (RECENT_PERIODS,),
        )

        coverage = cursor.fetchall()

        cursor.execute(COMMODITY_COVERAGE_QUERY)
        commodity_coverage = cursor.fetchall()

        quality_ok = (
            len(coverage) == RECENT_PERIODS
            and all(
                row["coverage_pct"] >= MIN_COVERAGE_PCT
                for row in coverage
            )
        )

        window_periods = REFERENCE_PERIODS + RECENT_PERIODS

        cursor.execute(
            DRIFT_COUNTS_QUERY,
            (
                window_periods + 1,
                RECENT_PERIODS,
                window_periods,
                window_periods,
            ),
        )

        drift_counts = cursor.fetchall()

    drift = calculate_drift(
        drift_counts,
        quality_ok,
    )

    return {
        "latest_run": latest_run,
        "runs": runs,
        "metrics": metrics,
        "data_quality": {
            "quality_ok": quality_ok,
            "minimum_coverage_pct": MIN_COVERAGE_PCT,
            "recent_coverage": coverage,
            "commodity_coverage": commodity_coverage,
        },
        "drift": drift,
    }