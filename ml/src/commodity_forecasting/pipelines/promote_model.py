# Evaluate the active model pair before allowing a champion promotion.

import numpy as np
import pandas as pd

from commodity_forecasting.config import HORIZONS
from commodity_forecasting.database import connect_database
from commodity_forecasting.tracking import configure_tracking
from commodity_forecasting.models.registry import REGISTRY_MODEL_NAME

import argparse
import json
from datetime import date

import mlflow

from commodity_forecasting.config import HISTORICAL_END_DATE
from commodity_forecasting.tracking import get_or_create_experiment


MIN_ORIGINS = 10
MAX_ORIGINS = 30
MIN_COVERAGE_PCT = 90.0
MIN_IMPROVEMENT_PCT = 2.0
MAX_HORIZON_DEGRADATION_PCT = 2.0


# Retrieve the active model versions from MLflow.
def get_active_versions(client):
    versions = []

    for alias in ["champion", "challenger"]:
        model = client.get_model_version_by_alias(
            REGISTRY_MODEL_NAME,
            alias,
        )

        if model.status != "READY":
            raise RuntimeError(f"{alias} model is not ready.")

        if (model.tags or {}).get("inference_validation") != "passed":
            raise RuntimeError(f"{alias} inference validation is missing.")

        versions.append(int(model.version))

    if versions[0] == versions[1]:
        raise ValueError("Champion and challenger must be different.")

    return tuple(versions)


# Compare both models using the same prospective forecast observations.
def load_comparison(champion_version, challenger_version):
    query = """
        WITH comparison_epoch AS (
            SELECT COALESCE(MAX(run_id), 0) AS last_other_run
            FROM forecasting.forecast_runs
            WHERE registry_name = %s
              AND (
                  champion_version <> %s
                  OR challenger_version <> %s
              )
        ),
        unique_runs AS (
            SELECT DISTINCT ON (r.origin_period)
                r.run_id,
                r.origin_period,
                r.total_series,
                r.generated_at
            FROM forecasting.forecast_runs r
            CROSS JOIN comparison_epoch e
            JOIN forecasting.reporting_calendar c1
              ON c1.reporting_period = r.origin_period + 1
            JOIN forecasting.reporting_calendar c7
              ON c7.reporting_period = r.origin_period + 7
            WHERE r.registry_name = %s
              AND r.champion_version = %s
              AND r.challenger_version = %s
              AND r.run_id > e.last_other_run
              AND c1.reporting_date >
                  (r.generated_at AT TIME ZONE 'Asia/Jakarta')::date
            ORDER BY
                r.origin_period,
                r.generated_at,
                r.run_id
        ),
        selected_runs AS (
            SELECT *
            FROM unique_runs
            ORDER BY origin_period DESC
            LIMIT %s
        ),
        totals AS (
            SELECT
                COUNT(*) AS origin_count,
                COALESCE(SUM(total_series), 0) AS expected_points
            FROM selected_runs
        ),
        evaluated AS (
            SELECT
                f.horizon,
                COUNT(*) AS evaluated_points,
                AVG(ABS(f.champion_price - p.price)) AS champion_mae,
                AVG(ABS(f.challenger_price - p.price)) AS challenger_mae
            FROM selected_runs r
            JOIN forecasting.forecast_points f
              ON f.run_id = r.run_id
            JOIN forecasting.price_observations p
              ON p.series_id = f.series_id
             AND p.reporting_period = r.origin_period + f.horizon
            WHERE p.price IS NOT NULL
              AND p.first_observed_at > r.generated_at
            GROUP BY f.horizon
        )
        SELECT
            h.horizon,
            t.origin_count,
            t.expected_points,
            COALESCE(e.evaluated_points, 0),
            e.champion_mae,
            e.challenger_mae
        FROM generate_series(1, 7) AS h(horizon)
        CROSS JOIN totals t
        LEFT JOIN evaluated e
          ON e.horizon = h.horizon
        ORDER BY h.horizon
    """

    params = (
        REGISTRY_MODEL_NAME,
        champion_version,
        challenger_version,
        REGISTRY_MODEL_NAME,
        champion_version,
        challenger_version,
        MAX_ORIGINS,
    )

    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params)
            rows = cursor.fetchall()

    return pd.DataFrame(
        rows,
        columns=[
            "horizon",
            "origin_count",
            "expected_points",
            "evaluated_points",
            "champion_mae",
            "challenger_mae",
        ],
    )


# Calculate paired evaluation coverage for each forecast horizon.
def calculate_coverage(summary):
    return (
        summary["evaluated_points"]
        .div(summary["expected_points"].replace(0, np.nan))
        * 100
    )


# Calculate overall MAE using the number of evaluated predictions.
def calculate_overall_mae(summary):
    weights = summary["evaluated_points"].to_numpy(dtype=float)

    if weights.sum() == 0:
        return None, None

    champion = summary["champion_mae"].to_numpy(dtype=float)
    challenger = summary["challenger_mae"].to_numpy(dtype=float)

    evaluated = weights > 0

    return (
        float(np.average(champion[evaluated], weights=weights[evaluated])),
        float(np.average(challenger[evaluated], weights=weights[evaluated])),
    )


# Apply the promotion criteria without changing registry aliases.
def decide_promotion(summary):
    if set(summary["horizon"]) != set(HORIZONS):
        return False, "Incomplete forecast horizons."

    if summary["origin_count"].min() < MIN_ORIGINS:
        return False, "Insufficient mature forecast origins."

    coverage = calculate_coverage(summary)

    if coverage.isna().any() or (coverage < MIN_COVERAGE_PCT).any():
        return False, "Insufficient evaluation coverage."

    errors = summary[
        ["champion_mae", "challenger_mae"]
    ].to_numpy(dtype=float)

    if not np.isfinite(errors).all() or (errors < 0).any():
        return False, "Invalid evaluation metrics."

    champion_mae, challenger_mae = calculate_overall_mae(summary)

    if champion_mae is None or champion_mae <= 0:
        return False, "Champion MAE cannot support relative comparison."

    improvement = (
        (champion_mae - challenger_mae)
        / champion_mae
        * 100
    )

    if improvement < MIN_IMPROVEMENT_PCT:
        return False, "Overall MAE improvement is insufficient."

    maximum_mae = (
        summary["champion_mae"]
        * (1 + MAX_HORIZON_DEGRADATION_PCT / 100)
    )

    if (summary["challenger_mae"] > maximum_mae).any():
        return False, "Excessive degradation on a forecast horizon."

    return True, "All promotion criteria satisfied."


def get_promotion_state():
    client = configure_tracking()

    champion_version, challenger_version = get_active_versions(client)

    summary = load_comparison(
        champion_version,
        challenger_version,
    )

    should_promote, reason = decide_promotion(summary)

    return {
        "champion_version": champion_version,
        "challenger_version": challenger_version,
        "summary": summary,
        "should_promote": should_promote,
        "reason": reason,
    }

# Read version numbers without requiring different aliases.
def read_alias_pair(client):
    return tuple(
        int(
            client.get_model_version_by_alias(
                REGISTRY_MODEL_NAME,
                alias,
            ).version
        )
        for alias in ["champion", "challenger"]
    )


# Update aliases and recover from a partial promotion when possible.
def update_alias_pair(client, expected, desired):
    if read_alias_pair(client) != expected:
        raise RuntimeError("Registry aliases changed during evaluation.")

    if desired[0] == desired[1]:
        raise ValueError("Active model versions must be different.")

    if expected == desired:
        return False

    try:
        # Change the challenger first, keeping the old champion until the final step.
        for alias, index in [
            ("challenger", 1),
            ("champion", 0),
        ]:
            if expected[index] != desired[index]:
                client.set_registered_model_alias(
                    REGISTRY_MODEL_NAME,
                    alias,
                    str(desired[index]),
                )

        if read_alias_pair(client) != desired:
            raise RuntimeError("Alias update validation failed.")

    except Exception as error:
        current = read_alias_pair(client)

        if current == desired:
            return True

        partial = (expected[0], desired[1])

        if current == partial and current != expected:
            client.set_registered_model_alias(
                REGISTRY_MODEL_NAME,
                "challenger",
                str(expected[1]),
            )

        if read_alias_pair(client) != expected:
            raise RuntimeError(
                "Alias recovery failed. Manual inspection required."
            ) from error

        raise RuntimeError(
            "Alias update failed. Original aliases restored."
        ) from error

    return True

# Track model lifecycle changes in the monitoring experiment.
def record_alias_change(
    client,
    expected,
    desired,
    action,
    summary=None,
):
    experiment_id = get_or_create_experiment(
        client,
        "commodity-price-forecasting-monitoring",
    )

    with mlflow.start_run(
        experiment_id=experiment_id,
        run_name=action,
    ):
        mlflow.log_params({
            "previous_champion": expected[0],
            "previous_challenger": expected[1],
            "next_champion": desired[0],
            "next_challenger": desired[1],
        })

        mlflow.set_tag("alias_update_status", "pending")

        if summary is not None:
            mlflow.log_dict(
                {
                    "evaluation": json.loads(
                        summary.to_json(orient="records")
                    )
                },
                "promotion_evidence.json",
            )

        try:
            changed = update_alias_pair(
                client,
                expected,
                desired,
            )

        except Exception:
            mlflow.set_tag(
                "alias_update_status",
                "failed_or_unknown",
            )
            raise

        mlflow.set_tag(
            "alias_update_status",
            "applied" if changed else "unchanged",
        )

    return changed

# Promote only when the prospective evaluation passes.
def apply_promotion(state):
    if not state["should_promote"]:
        print("\nSKIP PROMOTION")
        print(f"Reason: {state['reason']}")
        return False

    client = configure_tracking()

    expected = (
        state["champion_version"],
        state["challenger_version"],
    )

    desired = (
        expected[1],
        expected[0],
    )

    changed = record_alias_change(
        client=client,
        expected=expected,
        desired=desired,
        action="champion-promotion",
        summary=state["summary"],
    )

    if changed:
        print("\nPROMOTION COMPLETED")
        print(f"Champion version:   {desired[0]}")
        print(f"Challenger version: {desired[1]}")

    return changed

# Accept only validated candidates trained on newer data.
def activate_candidate(version):
    client = configure_tracking()

    expected = get_active_versions(client)

    if version == expected[1]:
        print("NO CHANGES: Candidate is already the challenger.")
        return False

    if version == expected[0]:
        raise ValueError("Candidate is already the champion.")

    candidate = client.get_model_version(
        REGISTRY_MODEL_NAME,
        str(version),
    )

    tags = candidate.tags or {}

    if (
        candidate.status != "READY"
        or tags.get("role_at_registration") != "candidate"
        or tags.get("inference_validation") != "passed"
        or not tags.get("retraining_data_end")
    ):
        raise ValueError(
            "Candidate has not completed validated retraining."
        )

    candidate_date = date.fromisoformat(
        tags["retraining_data_end"]
    )

    active_dates = [date.fromisoformat(HISTORICAL_END_DATE)]

    for active_version in expected:
        active_model = client.get_model_version(
            REGISTRY_MODEL_NAME,
            str(active_version),
        )

        data_end = (active_model.tags or {}).get(
            "retraining_data_end"
        )

        if data_end:
            active_dates.append(date.fromisoformat(data_end))

    if candidate_date <= max(active_dates):
        raise ValueError(
            "Candidate does not use newer training data."
        )

    desired = (
        expected[0],
        version,
    )

    changed = record_alias_change(
        client=client,
        expected=expected,
        desired=desired,
        action="challenger-activation",
    )

    if changed:
        print("\nCANDIDATE ACTIVATED")
        print(f"Champion version:   {desired[0]}")
        print(f"Challenger version: {desired[1]}")

    return changed

# Display registered versions and their current roles.
def list_versions():
    client = configure_tracking()

    champion, challenger = read_alias_pair(client)

    versions = client.search_model_versions(
        f"name = '{REGISTRY_MODEL_NAME}'"
    )

    records = []

    for model in sorted(
        versions,
        key=lambda item: int(item.version),
    ):
        version = int(model.version)
        tags = model.tags or {}

        aliases = []

        if version == champion:
            aliases.append("champion")

        if version == challenger:
            aliases.append("challenger")

        records.append({
            "version": version,
            "algorithm": tags.get("algorithm", "-"),
            "alias": ", ".join(aliases) or "-",
            "status": model.status,
            "retraining_data_end": tags.get(
                "retraining_data_end", "-"
            ),
        })

    print(pd.DataFrame(records).to_string(index=False))

# Select a newer retrained candidate after the current challenger is evaluated.
def activate_latest_candidate():
    client = configure_tracking()

    active_versions = get_active_versions(client)

    versions = client.search_model_versions(
        f"name = '{REGISTRY_MODEL_NAME}'"
    )

    active_dates = [
        date.fromisoformat(HISTORICAL_END_DATE)
    ]

    for model in versions:
        if int(model.version) in active_versions:
            data_end = (model.tags or {}).get(
                "retraining_data_end"
            )

            if data_end:
                active_dates.append(
                    date.fromisoformat(data_end)
                )

    candidates = []

    for model in versions:
        tags = model.tags or {}
        data_end = tags.get("retraining_data_end")

        if (
            int(model.version) not in active_versions
            and model.status == "READY"
            and tags.get("role_at_registration") == "candidate"
            and tags.get("inference_validation") == "passed"
            and data_end
            and date.fromisoformat(data_end) > max(active_dates)
        ):
            candidates.append((
                date.fromisoformat(data_end),
                int(model.version),
            ))

    if not candidates:
        print("SKIP ACTIVATION: No newer validated candidate.")
        return False

    # Give the current challenger enough time to complete its evaluation.
    state = get_promotion_state()
    summary = state["summary"]
    coverage = calculate_coverage(summary)

    if (
        summary["origin_count"].min() < MIN_ORIGINS
        or coverage.isna().any()
        or (coverage < MIN_COVERAGE_PCT).any()
        or not np.isfinite(
            summary[["champion_mae", "challenger_mae"]]
            .to_numpy(dtype=float)
        ).all()
        or state["should_promote"]
    ):
        print("SKIP ACTIVATION: Current challenger requires review.")
        return False

    _, latest_version = max(candidates)

    return activate_candidate(latest_version)

def main():
    parser = argparse.ArgumentParser(
        description="Manage model promotion and challenger activation"
    )

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--activate-candidate", type=int)
    mode.add_argument("--list", action="store_true", dest="list_versions")
    mode.add_argument("--activate-latest", action="store_true")

    args = parser.parse_args()
    if args.activate_latest:
        activate_latest_candidate()
        return

    if args.list_versions:
        list_versions()
        return

    if args.activate_candidate is not None:
        activate_candidate(args.activate_candidate)
        return
    state = get_promotion_state()

    summary = state["summary"].copy()
    summary["coverage_pct"] = calculate_coverage(summary)

    print("\nMODEL PROMOTION EVALUATION")
    print("=" * 80)

    print(f"Champion version:   {state['champion_version']}")
    print(f"Challenger version: {state['challenger_version']}")

    print()
    print(
        summary.round(3).to_string(
            index=False,
            na_rep="N/A",
        )
    )

    champion_mae, challenger_mae = calculate_overall_mae(summary)

    if champion_mae is not None and champion_mae > 0:
        improvement = (
            (champion_mae - challenger_mae)
            / champion_mae
            * 100
        )

        print(f"\nOverall champion MAE:   {champion_mae:,.3f}")
        print(f"Overall challenger MAE: {challenger_mae:,.3f}")
        print(f"MAE improvement:        {improvement:.3f}%")

    print("\nPROMOTION DECISION")
    print("=" * 80)

    print(
        "PROMOTION ELIGIBLE"
        if state["should_promote"]
        else "KEEP CURRENT CHAMPION"
    )

    print(f"Reason: {state['reason']}")
    if args.apply:
        apply_promotion(state)
    else:
        print("Registry aliases unchanged.")


if __name__ == "__main__":
    main()