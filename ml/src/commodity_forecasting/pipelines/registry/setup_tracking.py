# Verify the configured MLflow services or launch the local tracking UI.
import argparse
import json
import os
import subprocess
import tempfile

from pathlib import Path

import mlflow

from commodity_forecasting.tracking import (
    configure_tracking,
    get_or_create_experiment,
)


# Round-trip a test run and artifact, then check registry access.
def smoke_test() -> None:
    client = configure_tracking()

    experiment_name = (
        "commodity-forecasting-infrastructure"
    )

    experiment_id = get_or_create_experiment(
        client,
        experiment_name,
    )

    payload = {
        "project": "Commodity Price Forecasting",
        "purpose": "infrastructure smoke test",
    }

    with mlflow.start_run(
        experiment_id=experiment_id,
        run_name="infrastructure-smoke-test",
    ) as run:
        mlflow.log_param(
            "backend_store",
            "supabase-postgresql",
        )

        mlflow.log_param(
            "artifact_store",
            "backblaze-b2",
        )

        mlflow.log_metric(
            "connection_test",
            1.0,
        )

        mlflow.log_dict(
            payload,
            "smoke_test.json",
        )

        run_id = run.info.run_id

    # Verify stored run metadata
    saved_run = client.get_run(run_id)

    assert saved_run.info.status == "FINISHED"

    assert (
        saved_run.data.params["backend_store"]
        == "supabase-postgresql"
    )

    assert (
        saved_run.data.metrics["connection_test"]
        == 1.0
    )

    # Verify remote artifact
    with tempfile.TemporaryDirectory() as directory:
        artifact_path = client.download_artifacts(
            run_id,
            "smoke_test.json",
            directory,
        )

        with Path(artifact_path).open(
            "r", encoding="utf-8"
        ) as file:
            saved_payload = json.load(file)

        assert saved_payload == payload

    # Verify registry access
    client.search_registered_models(max_results=10)

    print("\nMLFLOW INFRASTRUCTURE VALIDATION")
    print("=" * 50)
    print("PostgreSQL connection: PASSED")
    print("Experiment tracking: PASSED")
    print("Remote artifact upload: PASSED")
    print("Remote artifact download: PASSED")
    print("Model registry access: PASSED")
    print(f"Experiment ID: {experiment_id}")
    print(f"Run ID: {run_id}")
    print("=" * 50)


# Start the local MLflow UI with the same stores used by the pipelines.
def launch_ui() -> None:
    configure_tracking()

    environment = os.environ.copy()

    environment["MLFLOW_BACKEND_STORE_URI"] = (
        os.environ["MLFLOW_TRACKING_URI"]
    )

    environment["MLFLOW_REGISTRY_STORE_URI"] = (
        os.environ["MLFLOW_TRACKING_URI"]
    )

    # Bind the UI locally and let clients access artifact storage directly.
    command = [
        "mlflow",
        "server",
        "--host",
        "127.0.0.1",
        "--port",
        "5000",
        "--workers",
        "1",
        "--no-serve-artifacts",
        "--default-artifact-root",
        os.environ["MLFLOW_ARTIFACT_ROOT"],
    ]

    subprocess.run(
        command,
        env=environment,
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Setup MLflow tracking"
    )

    parser.add_argument(
        "--ui",
        action="store_true",
        help="Launch local MLflow UI",
    )

    args = parser.parse_args()

    if args.ui:
        launch_ui()
    else:
        smoke_test()


if __name__ == "__main__":
    main()