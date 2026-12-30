# Record data and forecast monitoring results in MLflow.

import tempfile

from datetime import datetime, timezone
from pathlib import Path

import mlflow
import pandas as pd

from commodity_forecasting.tracking import (
    configure_tracking,
    get_or_create_experiment,
)

from commodity_forecasting.pipelines.monitoring.monitor_data import (
    load_recent_prices,
    summarize_data,
    REFERENCE_PERIODS,
    RECENT_PERIODS,
    MIN_COVERAGE_PCT,
)

from commodity_forecasting.pipelines.monitoring.monitor_forecasts import (
    load_monitoring_data,
)


EXPERIMENT_NAME = "commodity-price-forecasting-monitoring"

RUN_LIMIT = 10


# Record available performance metrics without logging missing values as zero.
def log_forecast_metrics(runs, metrics):
    if runs.empty:
        mlflow.set_tag("performance_status", "NO_FORECAST_RUNS")
        return

    latest_run = runs.iloc[0]

    mlflow.log_params({
        "latest_forecast_run": int(latest_run["run_id"]),
        "champion_version": int(latest_run["champion_version"]),
        "challenger_version": int(latest_run["challenger_version"]),
    })

    mlflow.log_metric(
        "forecast_coverage_pct",
        float(latest_run["coverage_pct"]),
    )

    if metrics.empty:
        mlflow.set_tag("performance_status", "NO_FORECAST_POINTS")
        return

    for column in [
        "total_points",
        "pending_period",
        "missing_actual",
        "not_prospective",
        "evaluated",
    ]:
        mlflow.log_metric(
            f"recent_forecasts_{column}",
            float(metrics[column].sum()),
        )

    evaluated = metrics[metrics["evaluated"] > 0]

    if evaluated.empty:
        mlflow.set_tag("performance_status", "WAITING_FOR_ACTUALS")
        return

    # Use the most recent run with evaluable predictions.
    evaluated_run = runs[
        runs["run_id"].isin(evaluated["run_id"])
    ].iloc[0]

    selected = evaluated[
        evaluated["run_id"] == evaluated_run["run_id"]
    ]

    mlflow.log_params({
        "evaluated_forecast_run": int(evaluated_run["run_id"]),
        "evaluated_champion_version": int(
            evaluated_run["champion_version"]
        ),
        "evaluated_challenger_version": int(
            evaluated_run["challenger_version"]
        ),
    })

    metric_names = [
        "champion_mae",
        "challenger_mae",
        "champion_rmse",
        "challenger_rmse",
        "champion_mape",
        "challenger_mape",
    ]

    for row in selected.itertuples(index=False):
        for name in metric_names:
            value = getattr(row, name)

            if pd.notna(value):
                mlflow.log_metric(
                    f"{name}_h{row.horizon}",
                    float(value),
                )

    mlflow.set_tag("performance_status", "AVAILABLE")


def main():
    report = summarize_data(load_recent_prices())

    runs, forecast_metrics = load_monitoring_data(RUN_LIMIT)

    coverage = report["coverage"]
    latest = coverage.iloc[-1]

    client = configure_tracking()

    experiment_id = get_or_create_experiment(
        client,
        EXPERIMENT_NAME,
    )

    run_name = (
        "monitoring-"
        + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    )

    with mlflow.start_run(
        experiment_id=experiment_id,
        run_name=run_name,
    ) as run:

        mlflow.log_params({
            "reference_periods": REFERENCE_PERIODS,
            "recent_periods": RECENT_PERIODS,
            "coverage_threshold": MIN_COVERAGE_PCT,
            "forecast_run_limit": RUN_LIMIT,
        })

        mlflow.set_tags({
            "pipeline": "production-monitoring",
            "latest_reporting_date": str(latest["reporting_date"]),
            "data_quality_status": (
                "PASS" if report["quality_ok"] else "WARNING"
            ),
            "drift_status": report["drift_status"],
            "drift_provisional": str(not report["quality_ok"]).lower(),
        })

        mlflow.log_metrics({
            "latest_coverage_pct": float(latest["coverage_pct"]),
            "latest_observed_prices": float(latest["observed_prices"]),
            "latest_missing_prices": float(latest["missing_prices"]),
            "recent_mean_coverage_pct": float(
                coverage["coverage_pct"].mean()
            ),
            "data_quality_pass": float(report["quality_ok"]),
            "comparable_series": float(report["comparable_series"]),
        })

        if report["psi"] is not None:
            mlflow.log_metric(
                "price_change_psi",
                report["psi"],
            )

        log_forecast_metrics(runs, forecast_metrics)

        # Store aggregate monitoring reports in the artifact store.
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)

            coverage.to_csv(
                output / "data_coverage.csv",
                index=False,
            )

            report["commodity_coverage"].to_csv(
                output / "commodity_coverage.csv",
                index=False,
            )

            if report["comparison"] is not None:
                report["comparison"].to_csv(
                    output / "price_drift.csv",
                    index=False,
                )

            runs.to_csv(
                output / "forecast_runs.csv",
                index=False,
            )

            forecast_metrics.to_csv(
                output / "forecast_metrics.csv",
                index=False,
            )

            mlflow.log_artifacts(
                str(output),
                artifact_path="monitoring",
            )

        run_id = run.info.run_id

    saved_run = client.get_run(run_id)

    if saved_run.info.status != "FINISHED":
        raise RuntimeError("Monitoring run did not finish successfully.")

    artifacts = client.list_artifacts(run_id, "monitoring")

    print("\nMONITORING LOGGING COMPLETED")
    print("=" * 60)
    print(f"Experiment: {EXPERIMENT_NAME}")
    print(f"Run ID: {run_id}")
    print(f"Artifacts saved: {len(artifacts)}")
    print(f"Run status: {saved_run.info.status}")


if __name__ == "__main__":
    main()