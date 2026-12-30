# Initialize forecast aliases in MLflow and register new candidates for later review.
import argparse
import hashlib
import json
import logging
import subprocess

from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

import mlflow
import pandas as pd

from mlflow.exceptions import MlflowException
from mlflow.models import infer_signature

from commodity_forecasting.config import (
    GROUP_KEYS,
    HORIZONS,
    SPLIT_PERIODS,
)

from commodity_forecasting.tracking import (
    configure_tracking,
    get_or_create_experiment,
)

from commodity_forecasting.models.forecasting import (
    predict,
)

from commodity_forecasting.models.registry import (
    REGISTRY_MODEL_NAME,
    SEQUENCE_LENGTH,
    NaiveForecastModel,
    BiLSTMRegistryModel,
    prepare_model_input,
)

from commodity_forecasting.pipelines.training.evaluate_models import (
    evaluate_test_predictions,
)


logger = logging.getLogger(__name__)

PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)

    return digest.hexdigest()


def load_dataset(path: Path) -> pd.DataFrame:
    return pd.read_csv(
        path,
        parse_dates=["date", "last_observed_date"],
        low_memory=False,
    )


# Record the source revision and dataset fingerprint used for registration.
def log_lineage(
    input_path: Path,
    include_dvc_metadata: bool = False,
) -> None:
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        text=True,
    ).strip()

    changed = subprocess.check_output(
        ["git", "status", "--porcelain"],
        text=True,
    ).strip()

    mlflow.set_tags({
        "git_commit_at_registration": commit,
        "git_worktree_dirty": str(bool(changed)).lower(),
    })

    mlflow.log_param(
        "dataset_sha256_at_registration",
        file_sha256(input_path),
    )

    if include_dvc_metadata:
        paths = [
            Path("dvc.yaml"),
            Path("dvc.lock"),
            Path("data/raw.dvc"),
            Path("models/bilstm.pt.dvc"),
            Path("models/dl_preprocessor.joblib.dvc"),
        ]

        for path in paths:
            if path.exists():
                mlflow.log_artifact(
                    str(path),
                    artifact_path="lineage",
                )


def model_requirements() -> list[str]:
    packages = [
        "mlflow",
        "numpy",
        "pandas",
        "torch",
        "joblib",
        "scikit-learn",
        "cloudpickle",
    ]

    return [
        f"{package}=={version(package).split('+')[0]}"
        for package in packages
    ]


# Block bootstrap if it could overwrite either serving alias.
def ensure_bootstrap_allowed(client) -> None:
    try:
        registered = client.get_registered_model(
            REGISTRY_MODEL_NAME
        )

    except MlflowException as error:
        if error.error_code == "RESOURCE_DOES_NOT_EXIST":
            return

        raise

    aliases = registered.aliases or {}

    if "champion" in aliases or "challenger" in aliases:
        raise RuntimeError(
            "Registry is already initialized. "
            "Bootstrap must not overwrite active aliases."
        )


# Convert local forecasts to the registry model's schema for inference checks.
def create_expected_output(
    predictions: pd.DataFrame,
    prefix: str,
) -> pd.DataFrame:
    columns = [
        f"{prefix}_h{horizon}"
        for horizon in HORIZONS
    ]

    result = predictions[
        ["date", *GROUP_KEYS, *columns]
    ].copy()

    result = result.rename(
        columns={
            f"{prefix}_h{horizon}": f"prediction_h{horizon}"
            for horizon in HORIZONS
        }
    )

    return result.sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)


# Log held-out scores for one model, both overall and by horizon.
def log_historical_metrics(
    model_name: str,
    horizon_metrics: pd.DataFrame,
    overall_metrics: pd.DataFrame,
) -> None:
    overall = overall_metrics.loc[
        overall_metrics["model"] == model_name
    ].iloc[0]

    mlflow.log_param(
        "test_samples",
        int(overall["samples"]),
    )

    for metric in ["MAE", "RMSE", "MAPE"]:
        mlflow.log_metric(
            f"test_{metric.lower()}",
            float(overall[metric]),
        )

    rows = horizon_metrics.loc[
        horizon_metrics["model"] == model_name
    ]

    for _, row in rows.iterrows():
        horizon = int(row["horizon"])

        for metric in ["MAE", "RMSE", "MAPE"]:
            mlflow.log_metric(
                f"test_{metric.lower()}_h{horizon}",
                float(row[metric]),
            )

    mlflow.log_text(
        rows.to_csv(index=False),
        "evaluation/test_metrics.csv",
    )


# Package an MLflow model and register it after its predictions match the reference.
def log_and_register(
    client,
    python_model,
    algorithm: str,
    role: str,
    model_input: pd.DataFrame,
    expected: pd.DataFrame,
    artifacts: dict | None = None,
):
    # Use complete windows and the baseline's shared output schema to infer the signature.
    sample = model_input.iloc[
        :SEQUENCE_LENGTH * 2
    ].copy()

    signature = infer_signature(
        sample,
        NaiveForecastModel().predict(
            None,
            sample,
        ),
    )

    model_info = mlflow.pyfunc.log_model(
        name="model",
        python_model=python_model,
        artifacts=artifacts,
        code_paths=[str(PACKAGE_ROOT)],
        signature=signature,
        input_example=sample,
        pip_requirements=model_requirements(),
    )

    # Verify remote model loading and inference
    loaded_model = mlflow.pyfunc.load_model(
        model_info.model_uri
    )

    actual = loaded_model.predict(
        model_input
    ).sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)

    expected = expected.sort_values(
        GROUP_KEYS + ["date"]
    ).reset_index(drop=True)

    pd.testing.assert_frame_equal(
        actual,
        expected,
        check_dtype=False,
        check_exact=False,
        rtol=1e-6,
        atol=0.02,
    )

    mlflow.set_tag(
        "inference_validation",
        "passed",
    )

    registered = mlflow.register_model(
        model_uri=model_info.model_uri,
        name=REGISTRY_MODEL_NAME,
    )

    client.set_model_version_tag(
        REGISTRY_MODEL_NAME,
        registered.version,
        "algorithm",
        algorithm,
    )

    client.set_model_version_tag(
        REGISTRY_MODEL_NAME,
        registered.version,
        "role_at_registration",
        role,
    )

    client.set_model_version_tag(
        REGISTRY_MODEL_NAME,
        registered.version,
        "inference_validation",
        "passed",
    )

    logger.info(
        "Registered %s as version %s",
        algorithm,
        registered.version,
    )

    return registered


# Initialize the persistence champion and BiLSTM challenger after inference checks.
def bootstrap_registry(
    input_path: Path,
    policy_path: Path,
) -> None:
    client = configure_tracking()

    ensure_bootstrap_allowed(client)

    experiment_id = get_or_create_experiment(client)

    existing_versions = client.search_model_versions(
        f"name = '{REGISTRY_MODEL_NAME}'"
    )

    # Reproduce the historical scores and latest forecasts for the bootstrap versions.
    dataset_hash = file_sha256(input_path)

    data = load_dataset(input_path)

    predictions = predict(
        data=data,
        policy_path=policy_path,
        start_date=SPLIT_PERIODS["test"][0],
    )

    horizon_metrics, overall_metrics = (
        evaluate_test_predictions(
            data,
            predictions,
        )
    )

    origin_date = data["date"].max()

    model_input = prepare_model_input(
        data,
        origin_date,
    )

    latest = predictions.loc[
        predictions["date"] == origin_date
    ].copy()

    with policy_path.open(
        "r", encoding="utf-8"
    ) as file:
        policy = json.load(file)

    artifacts = {
        "checkpoint": str(
            Path(
                policy["challenger"]["model_path"]
            ).resolve()
        ),
        "preprocessor": str(
            Path(
                policy["challenger"]["preprocessor_path"]
            ).resolve()
        ),
    }

    candidates = [
        (
            "Naive Forecast",
            "champion",
            NaiveForecastModel(),
            None,
        ),
        (
            "BiLSTM",
            "challenger",
            BiLSTMRegistryModel(),
            artifacts,
        ),
    ]

    versions = {}

    for algorithm, role, model, model_artifacts in candidates:
        expected = create_expected_output(
            latest,
            role,
        )

        recovered_version = None

        # Recover previous successful registration
        for existing in sorted(
            existing_versions,
            key=lambda item: int(item.version),
            reverse=True,
        ):
            if existing.status != "READY":
                continue

            run_id = existing.run_id

            if not run_id:
                model_id = getattr(
                    existing, "model_id", None
                )

                if model_id:
                    run_id = client.get_logged_model(
                        model_id
                    ).source_run_id

            if not run_id:
                continue

            source_run = client.get_run(run_id)

            tags = source_run.data.tags
            parameters = source_run.data.params

            # Reuse a version only when its run matches the role, algorithm, and dataset.
            matches = (
                tags.get("role_at_registration") == role
                and parameters.get("algorithm") == algorithm
                and parameters.get(
                    "dataset_sha256_at_registration"
                ) == dataset_hash
            )

            if not matches:
                continue

            logger.info(
                "Recovering %s version %s",
                algorithm,
                existing.version,
            )

            loaded_model = mlflow.pyfunc.load_model(
                f"models:/{REGISTRY_MODEL_NAME}/{existing.version}"
            )

            actual = loaded_model.predict(
                model_input
            ).sort_values(
                GROUP_KEYS + ["date"]
            ).reset_index(drop=True)

            pd.testing.assert_frame_equal(
                actual,
                expected,
                check_dtype=False,
                check_exact=False,
                rtol=1e-6,
                atol=0.02,
            )

            version_tags = {
                "algorithm": algorithm,
                "role_at_registration": role,
                "inference_validation": "passed",
                "registry_recovery": "passed",
            }

            for key, value in version_tags.items():
                client.set_model_version_tag(
                    REGISTRY_MODEL_NAME,
                    existing.version,
                    key,
                    value,
                )

            recovered_version = existing.version

            logger.info(
                "Recovery validation PASSED for version %s",
                recovered_version,
            )

            break

        if recovered_version is not None:
            versions[role] = recovered_version
            continue

        # If versions already exist, require a matching champion before proceeding.
        if existing_versions and role == "champion":
            raise RuntimeError(
                "Existing model versions found, but no "
                "matching champion could be recovered."
            )

        # Register missing model
        with mlflow.start_run(
            experiment_id=experiment_id,
            run_name=f"bootstrap-{role}",
        ):
            mlflow.log_params({
                "algorithm": algorithm,
                "sequence_length": SEQUENCE_LENGTH,
                "forecast_horizons": len(HORIZONS),
            })

            mlflow.set_tags({
                "role_at_registration": role,
                "evaluation_scope": "historical_test_reproduction",
            })

            log_lineage(
                input_path,
                include_dvc_metadata=True,
            )

            log_historical_metrics(
                algorithm,
                horizon_metrics,
                overall_metrics,
            )

            registered = log_and_register(
                client=client,
                python_model=model,
                algorithm=algorithm,
                role=role,
                model_input=model_input,
                expected=expected,
                artifacts=model_artifacts,
            )

            versions[role] = registered.version

    # Assign aliases after both models pass
    for role, model_version in versions.items():
        client.set_registered_model_alias(
            REGISTRY_MODEL_NAME,
            role,
            model_version,
        )

    print("\nMODEL REGISTRY INITIALIZED")
    print("=" * 50)
    print(f"Model: {REGISTRY_MODEL_NAME}")
    print(f"Champion: Naive Forecast v{versions['champion']}")
    print(f"Challenger: BiLSTM v{versions['challenger']}")
    print(f"Verified forecast series: {len(latest):,}")
    print("Remote model inference validation: PASSED")
    print("=" * 50)

# Register the candidate without changing the champion or challenger aliases.
def register_candidate(
    candidate_dir: Path,
    input_path: Path | None = None,
) -> None:
    client = configure_tracking()

    # Require both aliases to exist before adding a candidate.
    for alias in ["champion", "challenger"]:
        client.get_model_version_by_alias(
            REGISTRY_MODEL_NAME,
            alias,
        )

    experiment_id = get_or_create_experiment(
        client
    )

    metadata_path = (
        candidate_dir / "training_run.json"
    )

    history_path = (
        candidate_dir / "training_history.csv"
    )

    with metadata_path.open(
        "r", encoding="utf-8"
    ) as file:
        metadata = json.load(file)

    if input_path is None:
        input_path = Path(
            metadata["dataset_path"]
        )

    artifacts = {
        "checkpoint": str(
            (candidate_dir / "bilstm.pt").resolve()
        ),
        "preprocessor": str(
            (
                candidate_dir / "dl_preprocessor.joblib"
            ).resolve()
        ),
    }

    data = load_dataset(input_path)

    model_input = prepare_model_input(
        data,
        data["date"].max(),
    )

    # Reference inference from local candidate artifacts
    local_model = BiLSTMRegistryModel()

    local_model.load_context(
        SimpleNamespace(artifacts=artifacts)
    )

    expected = local_model.predict(
        None,
        model_input,
    )

    summary = metadata["metrics"]

    with mlflow.start_run(
        experiment_id=experiment_id,
        run_name="bilstm-candidate",
    ):
        mlflow.log_params(
            metadata["parameters"]
        )

        mlflow.log_param(
            "algorithm",
            "BiLSTM",
        )

        mlflow.log_param(
            "best_epoch",
            summary["best_epoch"],
        )

        mlflow.log_metric(
            "best_validation_mae",
            summary["best_validation_mae"],
        )

        mlflow.log_metric(
            "training_time_seconds",
            metadata["training_time_seconds"],
        )

        for horizon, mae in summary[
            "validation_mae_by_horizon"
        ].items():
            mlflow.log_metric(
                f"best_val_mae_{horizon.lower().replace('+', '')}",
                float(mae),
            )

        # Log per-epoch metrics so the candidate's training history is available in MLflow.
        history = pd.read_csv(history_path)

        for _, row in history.iterrows():
            metrics = {
                column: float(row[column])
                for column in history.columns
                if column != "epoch"
            }

            mlflow.log_metrics(
                metrics,
                step=int(row["epoch"]),
            )

        mlflow.log_artifact(
            str(metadata_path),
            artifact_path="training",
        )

        mlflow.log_artifact(
            str(history_path),
            artifact_path="training",
        )

        mlflow.set_tags({
            "role_at_registration": "candidate",
            "evaluation_scope": "historical_validation",
        })

        log_lineage(input_path)

        # Record the dataset lineage for automated retraining runs.
        retraining = metadata.get("retraining")

        if retraining:
            mlflow.log_params(retraining)

            mlflow.log_artifact(
                str(input_path.parent / "modeling_config.json"),
                artifact_path="training",
            )

            mlflow.log_artifacts(
                str(input_path.parent / "lineage"),
                artifact_path="lineage",
            )

        registered = log_and_register(
            client=client,
            python_model=BiLSTMRegistryModel(),
            algorithm="BiLSTM",
            role="candidate",
            model_input=model_input,
            expected=expected,
            artifacts=artifacts,
        )

        if retraining:
            client.set_model_version_tag(
                REGISTRY_MODEL_NAME,
                registered.version,
                "retraining_data_end",
                retraining["retraining_data_end"],
            )

    print("\nCANDIDATE REGISTERED")
    print(f"Version: {registered.version}")
    print("Champion alias unchanged")
    print("Challenger alias unchanged")
    print("Remote model inference validation: PASSED")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Manage forecasting model registry"
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--policy",
        type=Path,
        default=Path("models/forecast_policy.json"),
    )

    parser.add_argument(
        "--candidate-dir",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    if args.candidate_dir is not None:
        register_candidate(
            candidate_dir=args.candidate_dir,
            input_path=args.input,
        )
    else:
        bootstrap_registry(
            input_path=args.input or Path(
                "data/processed/modeling_dataset.csv.gz"
            ),
            policy_path=args.policy,
        )


if __name__ == "__main__":
    main()