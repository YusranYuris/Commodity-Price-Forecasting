# Monitor reporting coverage and changes in price distributions.

import numpy as np
import pandas as pd
from psycopg2.extras import RealDictCursor

from commodity_forecasting.database import connect_database


REFERENCE_PERIODS = 30
RECENT_PERIODS = 7
MIN_COVERAGE_PCT = 90.0

BANDS = ["No change", "0-1%", "1-5%", ">5%"]


# Load recent observations, including missing prices.
def load_recent_prices():
    query = """
        WITH recent_calendar AS (
            SELECT reporting_period, reporting_date
            FROM forecasting.reporting_calendar
            ORDER BY reporting_period DESC
            LIMIT %s
        )

        SELECT
            c.reporting_period,
            c.reporting_date,
            s.series_id,
            s.commodity,
            p.price
        FROM recent_calendar c
        CROSS JOIN forecasting.series s
        LEFT JOIN forecasting.price_observations p
            ON p.reporting_period = c.reporting_period
            AND p.series_id = s.series_id
        ORDER BY s.series_id, c.reporting_period
    """

    periods = REFERENCE_PERIODS + RECENT_PERIODS + 1

    with connect_database() as connection:
        with connection.cursor(
            cursor_factory=RealDictCursor
        ) as cursor:

            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(query, (periods,))

            return pd.DataFrame(cursor.fetchall())


# Calculate the proportion of prices actually observed.
def calculate_coverage(data, group_columns):
    coverage = (
        data.groupby(group_columns)
        .agg(
            total_series=("series_id", "size"),
            observed_prices=("price", "count"),
        )
        .reset_index()
    )

    coverage["missing_prices"] = (
        coverage["total_series"]
        - coverage["observed_prices"]
    )

    coverage["coverage_pct"] = (
        coverage["observed_prices"]
        / coverage["total_series"]
        * 100
    ).round(2)

    return coverage


# Calculate price changes using consecutive observed periods.
def build_price_changes(data):
    data = data.sort_values(
        ["series_id", "reporting_period"]
    ).copy()

    grouped = data.groupby("series_id")

    previous_price = grouped["price"].shift(1)
    previous_period = grouped["reporting_period"].shift(1)

    valid = (
        data["price"].notna()
        & previous_price.notna()
        & (
            data["reporting_period"] - previous_period == 1
        )
    )

    data["change_pct"] = (
        (data["price"] / previous_price - 1).abs() * 100
    )

    changes = data.loc[valid].copy()

    changes["change_band"] = pd.cut(
        changes["change_pct"],
        bins=[-np.inf, 0, 1, 5, np.inf],
        labels=BANDS,
    )

    return changes


# Give each comparable series equal weight.
def get_distribution(data):
    counts = pd.crosstab(
        data["series_id"],
        data["change_band"],
    ).reindex(columns=BANDS, fill_value=0)

    proportions = counts.div(
        counts.sum(axis=1),
        axis=0,
    )

    distribution = proportions.mean(axis=0)

    distribution = distribution.clip(lower=1e-6)

    return distribution / distribution.sum()


# Compare reference and recent price-change distributions.
def calculate_drift(reference, recent):
    reference_counts = reference.groupby("series_id").size()
    recent_counts = recent.groupby("series_id").size()

    comparable = reference_counts[
        reference_counts >= 15
    ].index.intersection(
        recent_counts[recent_counts >= 4].index
    )

    if comparable.empty:
        return None, None, 0

    reference = reference[
        reference["series_id"].isin(comparable)
    ]

    recent = recent[
        recent["series_id"].isin(comparable)
    ]

    reference_dist = get_distribution(reference)
    recent_dist = get_distribution(recent)

    psi = (
        (recent_dist - reference_dist)
        * np.log(recent_dist / reference_dist)
    ).sum()

    comparison = pd.DataFrame({
        "change_band": BANDS,
        "reference_pct": reference_dist.values * 100,
        "recent_pct": recent_dist.values * 100,
    })

    return comparison, float(psi), len(comparable)


# Build a reusable data monitoring report.
def summarize_data(data):
    if data.empty:
        raise ValueError("No observations available.")

    periods = sorted(data["reporting_period"].unique())

    recent_periods = periods[-RECENT_PERIODS:]

    reference_periods = periods[
        -(REFERENCE_PERIODS + RECENT_PERIODS):
        -RECENT_PERIODS
    ]

    recent_data = data[
        data["reporting_period"].isin(recent_periods)
    ]

    coverage = calculate_coverage(
        recent_data,
        ["reporting_date"],
    )

    latest_data = data[
        data["reporting_period"] == periods[-1]
    ]

    commodity_coverage = calculate_coverage(
        latest_data,
        ["commodity"],
    ).sort_values("coverage_pct")

    quality_ok = (
        len(recent_periods) == RECENT_PERIODS
        and (
            coverage["coverage_pct"] >= MIN_COVERAGE_PCT
        ).all()
    )

    comparison = None
    psi = None
    comparable_series = 0

    if len(reference_periods) == REFERENCE_PERIODS:
        changes = build_price_changes(data)

        reference = changes[
            changes["reporting_period"].isin(reference_periods)
        ]

        recent = changes[
            changes["reporting_period"].isin(recent_periods)
        ]

        comparison, psi, comparable_series = calculate_drift(
            reference,
            recent,
        )

    if psi is None:
        drift_status = "INSUFFICIENT DATA"
    elif psi >= 0.25:
        drift_status = "SIGNIFICANT SHIFT"
    elif psi >= 0.10:
        drift_status = "WARNING"
    else:
        drift_status = "STABLE"

    return {
        "coverage": coverage,
        "commodity_coverage": commodity_coverage,
        "quality_ok": bool(quality_ok),
        "comparison": comparison,
        "psi": psi,
        "comparable_series": comparable_series,
        "drift_status": drift_status,
    }


def main():
    report = summarize_data(load_recent_prices())

    coverage = report["coverage"]

    print("\nRECENT DATA COVERAGE")
    print("=" * 75)
    print(coverage.to_string(index=False))

    print("\nLOWEST COMMODITY COVERAGE")
    print("=" * 75)
    print(
        report["commodity_coverage"]
        .head(5)
        .to_string(index=False)
    )

    print("\nDATA QUALITY STATUS")
    print("=" * 75)
    print(
        f"Latest coverage: "
        f"{coverage.iloc[-1]['coverage_pct']:.2f}%"
    )

    status = "PASS" if report["quality_ok"] else "WARNING"
    print(f"Status: {status}")

    print("\nPRICE CHANGE DRIFT")
    print("=" * 75)

    if report["psi"] is None:
        print("Insufficient comparable observations.")
        return

    print(
        report["comparison"]
        .round(3)
        .to_string(index=False)
    )

    print(f"\nComparable series: {report['comparable_series']}")
    print(f"PSI: {report['psi']:.6f}")
    print(f"Drift status: {report['drift_status']}")

    if not report["quality_ok"]:
        print("Drift result is provisional.")


if __name__ == "__main__":
    main()