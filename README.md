![Commodity Price Forecasting project cover](docs/images/project-cover.webp)

# Commodity Price Forecasting

**An end-to-end MLOps system for short-term food price forecasting in Indonesia.**

![DVC](https://img.shields.io/badge/DVC-945DD6?style=flat-square&logo=dvc&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow-0194E2?style=flat-square&logo=mlflow&logoColor=white)
![Optuna](https://img.shields.io/badge/Optuna-2F4B7C?style=flat-square)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![Backblaze B2](https://img.shields.io/badge/Backblaze%20B2-E21E29?style=flat-square&logo=backblaze&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)

[**Live Demo**](https://commodity-price-forecasting.vercel.app) · [Tech Stack](#tech-stack) · [Architecture](#system-architecture) · [Model Results](#modeling-and-experimentation) · [Getting Started](#getting-started)

This side project explores how historical commodity prices can become a maintainable forecasting system. The focus is the machine learning lifecycle: reproducible datasets, model experimentation, experiment tracking and registry management, batch inference, monitoring, and automated delivery. The web dashboard is the application layer that makes the results accessible.

| Commodities | Provincial labels | Price series | Forecast horizon |
| :---: | :---: | :---: | :---: |
| **21** | **34** | **696** | **7 reporting periods** |

## Motivation

News about rising food prices in Indonesia inspired me to build a forecasting side project using real-world data. In November 2026, Indonesia's volatile food inflation reached **5.23% year-on-year**, even as the category fell by 0.53% month-on-month. In the second week of December, the national average price of cayenne pepper (*cabai rawit*) reached **IDR 84,062/kg**, above the upper reference price of IDR 57,000/kg, according to BPS figures reported by CNBC Indonesia.

I wanted to investigate how well historical prices could predict short-term movements across commodities and provinces, using traditional-market data from [PIHPS Nasional](https://www.bi.go.id/hargapangan/). More importantly, I wanted to understand what happens after a model leaves the notebook: how to reproduce its training data, manage new model versions, publish forecasts, and evaluate performance as new observations arrive.

[Bank Indonesia, November 2026 inflation analysis](https://www.bi.go.id/id/publikasi/laporan/Documents/Analisis-Inflasi-TPIP_November-2026.pdf) · [CNBC Indonesia, 14 December 2026](https://www.cnbcindonesia.com/news/20261214103702-4-793881/gegara-hujan-pagi-hari-harga-cabai-di-ri-naik-terus-bawang-ikut-mahal/amp)

## Tech Stack

| Area | Technologies | Role in the project |
| --- | --- | --- |
| Data processing and validation | Python 3.11, pandas, Pandera | Transform source workbooks, validate schemas, and prepare time-series features |
| Modeling | scikit-learn, XGBoost, PyTorch | Statistical baseline, regression experiments, and pooled BiLSTM forecasting |
| Hyperparameter optimization | **Optuna** | Tune XGBoost against chronological validation data during experimentation |
| Data and pipeline versioning | **DVC**, **Backblaze B2** | Version datasets, pipeline outputs, and selected benchmark artifacts |
| Experiment and model management | **MLflow**, PostgreSQL, Backblaze B2 | Track runs and metrics, store inference artifacts, and manage model versions and aliases |
| Monitoring and orchestration | Python, **GitHub Actions** | Execute batch jobs, measure data quality and drift, evaluate forecasts, and check retraining and promotion conditions |
| CI/CD and container delivery | GitHub Actions, Docker, Docker Compose, GHCR | Test the ML, backend, and frontend code; build and publish the backend image |
| Database and API | Supabase PostgreSQL, FastAPI, psycopg2 | Persist observed prices and forecasts; provide a read-only API |
| Frontend and hosting | Next.js, TypeScript, Tailwind CSS, Zod, Recharts, Railway, Vercel | Present stored forecasts and monitoring results through the hosted application |
| Testing | pytest, Vitest, ESLint, TypeScript | Validate pipeline logic, API contracts, and frontend code |

## System Architecture

```mermaid
flowchart TD
    subgraph Data["Data and versioning"]
        PIHPS["PIHPS exports"] --> Intake["Manual intake and validation"]
        Intake --> DVC["DVC: prepare_data / build_dataset"]
        DVC <-->|Versioned objects| B2["Backblaze B2"]
    end

    subgraph ML["Experimentation and model management"]
        Exp["Jupyter: baseline, ML models, Optuna"]
        Train["Operational BiLSTM training"]
        Registry["MLflow: runs, versions, aliases"]
        Exp -->|Benchmark and bootstrap| Registry
        Train -->|Validated candidate| Registry
    end

    subgraph Ops["Forecast operations"]
        Batch["Price sync and batch inference"]
        Monitor["Data quality, PSI and model performance"]
        Gate["Retraining and promotion checks"]
        Monitor --> Gate
        Gate -->|Retraining trigger| Train
    end

    subgraph Serving["Application serving"]
        DB["Supabase PostgreSQL: forecasting schema"]
        API["FastAPI on Railway"]
        Web["Next.js on Vercel"]
        DB --> API --> Web
    end

    DVC --> Exp
    DVC --> Train
    DVC -->|Locked dataset| Batch
    Registry -->|Champion and challenger| Batch
    Registry <-->|Model artifacts| B2
    Batch -->|Actuals and forecasts| DB
    DB --> Monitor
    Monitor -->|Monitoring runs| Registry
    Gate -->|Approved alias change| Registry
    Metadata["PostgreSQL: MLflow metadata"] --- Registry

    GH["GitHub Actions: forecasting"] -.-> Batch
    GH -.-> Monitor
    GH -.-> Gate
    CI["GitHub Actions: CI and image publication"] --> GHCR["GHCR"]
    GHCR -.-> API
```

The pipeline generates forecasts in batches and persists the results in PostgreSQL. FastAPI reads those results instead of loading model weights or running inference for every web request. This keeps the serving container independent of the training environment.

**DVC and MLflow have different responsibilities.** DVC associates dataset snapshots and pipeline outputs with a Git revision. It also tracks the initial BiLSTM checkpoint and fitted preprocessor used for the benchmark and registry bootstrap. MLflow manages registration and retraining runs, metrics, packaged inference models, model versions, and aliases. Both use Backblaze B2 for storage, while MLflow metadata and the application's forecasting data are managed in PostgreSQL.

## Dataset and Data Engineering

The historical benchmark is based on traditional-market price exports from [PIHPS Nasional](https://www.bi.go.id/hargapangan/), covering December 22, 2023 to December 22, 2026. The dataset represents 696 province–commodity series across 34 provincial labels and 21 commodity variants.

The target is the price for the next **seven reporting periods**, H+1 through H+7. These are not necessarily seven consecutive calendar days because the source reporting calendar can omit weekends, holidays, and other dates.

- **Incremental ingestion:** Incoming workbooks are acquired manually, checked against the canonical history, and merged without replacing an existing observation with an incoming blank. Revisions are recorded and accepted exports can be archived.
- **Data cleaning:** Original observations are preserved. Missing prices in the separate feature history may be forward-filled for at most three reporting periods.
- **Feature engineering:** Calendar features, price lags, trailing statistics, and multi-horizon targets are constructed in chronological order.
- **Leakage prevention:** Forecast origins and their targets must be in the same temporal split. The BiLSTM preprocessor is fitted using training dates only.
- **Operational eligibility:** Batch inference requires an observed origin price and a valid input history rather than silently publishing forecasts for missing observations.

[Data coverage report](ml/reports/data_coverage.csv) · [Data preparation](ml/src/commodity_forecasting/data/preparation.py) · [Feature engineering](ml/src/commodity_forecasting/features/engineering.py) · [Temporal split rules](ml/src/commodity_forecasting/features/targets.py)

## Modeling and Experimentation

The [model experimentation notebook](ml/notebooks/3_model_experimentation.ipynb) compares a persistence baseline, Ridge regression, XGBoost, and a pooled BiLSTM that predicts price changes relative to the origin. Optuna performs **10 XGBoost trials**, using validation horizons H+1, H+4, and H+7. The final evaluation compares persistence, BiLSTM, and a hybrid that uses persistence for H+1 and BiLSTM for H+2 through H+7.

| Split | Date range |
| --- | --- |
| Training | Through December 2025 |
| Validation | January–June 2026 |
| Held-out test | July 1–December 22, 2026 |

### Held-out results

All three final models are evaluated on the same **581,683 series–origin–horizon target pairs** in the historical benchmark.

| Model | MAE (IDR) ↓ | RMSE (IDR) ↓ | MAPE ↓ |
| --- | ---: | ---: | ---: |
| **Naive Forecast (persistence)** | **906.02** | **2,996.57** | 1.4630% |
| BiLSTM | 917.12 | 3,045.03 | 1.4582% |
| Hybrid | 916.77 | 3,045.08 | **1.4577%** |

![Held-out MAE, RMSE, and MAPE across forecast horizons](ml/reports/test_model_comparison.png)

BiLSTM performed better on validation MAE at horizons H+2–H+7, but persistence achieved the lowest MAE on every test horizon, with approximately **1.2% lower pooled test MAE** than BiLSTM.

Rather than deploying the more complex model simply because it is a neural network, the initial registry assigns persistence to the `champion` alias and BiLSTM to `challenger`. This provides a reliable baseline while allowing the challenger to be compared against actual future observations.

[Optuna trials](ml/reports/optuna_trials.csv) · [Validation winners](ml/reports/validation_winners.csv) · [Overall test metrics](ml/reports/overall_test_metrics.csv) · [Horizon-level metrics](ml/reports/test_metrics.csv)

Optuna remains part of the notebook experiments. Operational retraining uses the configured Python BiLSTM training pipeline; it does not automatically rerun the notebook hyperparameter search.

## MLOps Lifecycle

### Data versioning and reproducibility

Git tracks source code and the DVC metadata, while Backblaze B2 stores the data objects. The two main DVC stages are:

```mermaid
flowchart LR
    Raw["Versioned raw exports"] --> Prepare["prepare_data"]
    Prepare --> Clean["Cleaned price history"]
    Clean --> Build["build_dataset"]
    Build --> Dataset["Modeling dataset"]
```

The lock file associates each stage with dependency and output hashes. A new accepted dataset can therefore be reproduced, recorded in Git, and synchronized to remote storage.

[Incremental ingestion](ml/src/commodity_forecasting/pipelines/data/update_dataset.py) · [DVC pipeline](ml/dvc.yaml) · [DVC lock](ml/dvc.lock)

### Model registry and champion–challenger strategy

MLflow registers inference-ready models, preserving their associated metrics, artifacts, and model version. The aliases `champion` and `challenger` identify the two models used during a forecast run. The run records the concrete versions, dataset digest, and forecast policy so that predictions can be traced back to their inputs.

Both models forecast the same eligible series. Model promotion checks prospective observations and compares their errors over corresponding origins and horizons rather than selecting a model from its validation score alone.

[Registration](ml/src/commodity_forecasting/pipelines/registry/register_models.py) · [Promotion logic](ml/src/commodity_forecasting/pipelines/registry/promote_model.py)

### Batch forecasting, retraining, and publication

| Operation | Implementation |
| --- | --- |
| Update data | Manually acquire PIHPS exports, validate and merge the new observations, then reproduce and version the dataset. |
| Batch forecast | Resolve registry aliases to exact versions, make predictions, and persist eligibility records and forecast points transactionally. An identical dataset, origin, model pair, and policy reuse an existing run. |
| Retrain | The current rule considers recent data coverage, PSI drift (threshold 0.25 after 30 qualifying reporting periods), and a periodic refresh after 60 qualifying periods. Training reserves the latest 20 reporting periods for validation. |
| Promote | The current policy compares paired prospective errors, requires at least 10 origins with an arrived H+7 date, 90% pooled evaluation coverage per horizon, at least 2% overall MAE improvement, and no horizon with over 2% MAE degradation. |
| Automate | The forecasting workflow is configured for weekdays at 19:20 Jakarta time, manual dispatch, and pushes affecting dataset metadata. Source acquisition remains manual. |

Release hardening is in progress: the publication coverage rule and per-origin evaluation maturity calculation still require fixes. The policy above describes the current implementation; live promotion should remain gated until these changes have been validated.

[Forecasting workflow](.github/workflows/forecasting.yaml) · [Batch inference](ml/src/commodity_forecasting/pipelines/serving/batch_forecast.py) · [Retraining](ml/src/commodity_forecasting/pipelines/training/retrain_model.py)

## Monitoring and CI/CD

### Observability for forecasts

| Monitor | What it measures |
| --- | --- |
| Data quality | Observed-price coverage by reporting period and commodity; recent quality evaluation uses a 90% coverage threshold. |
| Data drift | Population Stability Index (PSI) comparing recent seven-period absolute price changes with a 30-period reference window; incomplete coverage makes the result provisional. |
| Forecast performance | MAE, RMSE, and MAPE per horizon when prospective actual prices are available, with pending, missing, and non-prospective targets distinguished. |
| Forecast lineage | Dataset SHA-256, origin date, model versions, and forecast policy recorded with published runs. |

Accuracy metrics are available only once actual target prices are observed. Missing actuals or missing reporting periods are not treated as zero forecast error.

### Continuous integration and delivery

GitHub Actions validates changes across the three layers: ML pytest, backend pytest, and frontend linting, type checks, Vitest, and Next.js build. A Docker smoke test checks the API image; the publishing workflow pushes commit-tagged and latest images to GitHub Container Registry. Railway hosts the backend, and Vercel hosts the frontend.

[CI workflow](.github/workflows/ci.yaml) · [Dockerfile](backend/Dockerfile) · [Docker Compose](compose.yaml)

## Application Showcase

[Open the live dashboard](https://commodity-price-forecasting.vercel.app)

The application is a read-only interface for existing price and forecast data, with three core views:

- **Market Overview** — price observations, reporting coverage, and forecast availability across provinces and commodities.
- **Forecast Explorer** — historical prices and side-by-side champion and challenger forecasts for a selected series.
- **Model Monitoring** — data quality, drift, forecast run coverage, and prospective evaluation metrics.

The FastAPI backend uses a database reader role, while the ML synchronization and forecast jobs use a separate writer role. The frontend fetches the API rather than connecting to PostgreSQL directly.

[Frontend](frontend) · [API routes](backend/app/routes.py) · [Database migrations](database/migrations)

## Repository Structure

```text
commodity-price-forecasting/
├── .dvc/                      # DVC repository and remote configuration
├── .github/workflows/          # CI, image publishing and forecast automation
├── ml/
│   ├── data/                   # DVC-managed data workspace
│   ├── models/                 # Benchmark artifact pointers and model policy
│   ├── notebooks/              # Experiments and evaluation
│   ├── reports/                # Model metrics and evaluation figures
│   ├── src/commodity_forecasting/
│   │   ├── data/               # Ingestion and cleaning
│   │   ├── features/           # Features and forecasting targets
│   │   ├── models/             # Model and inference logic
│   │   └── pipelines/          # Operational pipeline entry points
│   ├── tests/
│   ├── dvc.yaml
│   └── dvc.lock
├── database/migrations/       # PostgreSQL schema and access roles
├── backend/                    # FastAPI application
├── frontend/                   # Next.js dashboard
└── compose.yaml                # Local backend container
```

## Getting Started

### Run the tests without cloud credentials

Prerequisites: Git, Python 3.11, Node.js 22 LTS. The following commands assume Windows PowerShell and are run from the repository root.

**ML**

```powershell
Push-Location ml
py -3.11 -m venv .venv
$torchRequirement = (Select-String -Path requirements-ci.txt -Pattern '^torch==').Line
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu $torchRequirement
.\.venv\Scripts\python.exe -m pip install -r requirements-ci.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
.\.venv\Scripts\python.exe -m pytest tests -q
Pop-Location
```

**Backend**

```powershell
Push-Location backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q
Pop-Location
```

**Frontend**

```powershell
Push-Location frontend
npm ci
npm run lint
npm test
Pop-Location
```

### Run the application locally

The local Docker Compose configuration runs FastAPI. Data-backed pages require a provisioned Supabase database with the [database migrations](database/migrations) applied and observations and forecasts already loaded. Copy [`backend/.env.example`](backend/.env.example) to `backend/.env` if needed, and provide your own authorized reader connection settings.

From the repository root:

```powershell
docker compose up --build backend
```

In a second PowerShell window:

```powershell
Set-Location frontend
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm ci
npm run dev
```

Open the [dashboard](http://localhost:3000), [API documentation](http://127.0.0.1:8000/docs), or [database health check](http://127.0.0.1:8000/health/db).

### Reproduce the historical benchmark

The [ML requirements](ml/requirements.txt), [notebooks](ml/notebooks), reports, and DVC metadata document the experiment. To retrieve the exact dataset and model objects, authorized access to the configured DVC remote is required. With the ML dependencies and package installed and the remote configured, run from `ml/`:

```powershell
dvc pull data/raw.dvc prepare_data build_dataset models/bilstm.pt.dvc models/dl_preprocessor.joblib.dvc
```

Run the notebooks in numerical order in a separate checkout if revisiting experiments; they write processed datasets, reports, and model artifacts. The updated DVC lock must be synchronized with the remote before releasing the corresponding workflow.

## Limitations

- PIHPS exports are acquired manually, and some reporting dates or series contain missing observations.
- The historical benchmark permits forward-filled origin prices in some cases that operational inference excludes, so historical and live evaluation populations are not identical.
- The publication gate and model-promotion maturity checks are being hardened. Sparse origins can sharply reduce coverage.
- The system uses small-scale hosted infrastructure. Availability, object-storage transaction limits, and access to private versioned artifacts can affect reproducibility and automated jobs.
- Forecasts are experimental estimates, not guaranteed future prices or an official market outlook.

## References

- [PIHPS Nasional — Bank Indonesia](https://www.bi.go.id/hargapangan/)
- [Bank Indonesia — November 2026 inflation analysis](https://www.bi.go.id/id/publikasi/laporan/Documents/Analisis-Inflasi-TPIP_November-2026.pdf)
- [CNBC Indonesia — BPS food price reporting, 14 December 2026](https://www.cnbcindonesia.com/news/20261214103702-4-793881/gegara-hujan-pagi-hari-harga-cabai-di-ri-naik-terus-bawang-ikut-mahal/amp)

Documentation inspiration: [Energy Demand Forecasting](https://github.com/adin786/energy_forecast), [Solar Forecasting MLOps](https://github.com/ileardo/solar-forecasting-mlops), and [Time Series Forecasting MLOps](https://github.com/cleavestone/timeseries-forecast-mlops).
