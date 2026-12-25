# Shared MLflow setup for the PostgreSQL backend, S3 artifact storage, and experiments.
import os

import mlflow

from dotenv import load_dotenv
from mlflow import MlflowClient


# Load and validate the settings shared by tracking and the model registry.
def configure_tracking() -> MlflowClient:
    # Let caller-supplied environment variables take precedence over .env values.
    load_dotenv(".env", override=False)

    required_variables = [
        "MLFLOW_TRACKING_URI",
        "MLFLOW_ARTIFACT_ROOT",
        "MLFLOW_S3_ENDPOINT_URL",
        "AWS_DEFAULT_REGION",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
    ]

    missing = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing:
        raise ValueError(
            f"Missing environment variables: {missing}"
        )

    tracking_uri = os.environ["MLFLOW_TRACKING_URI"]
    artifact_root = os.environ["MLFLOW_ARTIFACT_ROOT"]

    if not tracking_uri.startswith(
        ("postgresql://", "postgresql+psycopg2://")
    ):
        raise ValueError("Invalid PostgreSQL tracking URI")

    if not artifact_root.startswith("s3://"):
        raise ValueError("Invalid artifact storage URI")

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_registry_uri(tracking_uri)

    return MlflowClient()


# Reuse a matching active experiment or create one when the name is unused.
def get_or_create_experiment(
    client: MlflowClient,
    experiment_name: str | None = None,
) -> str:
    if experiment_name is None:
        experiment_name = os.getenv(
            "MLFLOW_EXPERIMENT_NAME",
            "commodity-price-forecasting",
        )

    artifact_root = os.environ[
        "MLFLOW_ARTIFACT_ROOT"
    ].rstrip("/")

    artifact_location = (
        f"{artifact_root}/{experiment_name}"
    )

    existing = client.get_experiment_by_name(
        experiment_name
    )

    if existing is not None:
        if existing.lifecycle_stage != "active":
            raise ValueError("Experiment is not active")

        if existing.artifact_location.rstrip("/") != artifact_location:
            raise ValueError(
                "Experiment artifact location mismatch"
            )

        return existing.experiment_id

    return client.create_experiment(
        name=experiment_name,
        artifact_location=artifact_location,
    )