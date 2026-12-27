"""Read-only PostgreSQL connection for the forecasting API."""

import os
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]

def get_connection_settings():
    """Load and validate database connection settings."""
    load_dotenv(BACKEND_DIR / ".env", override=False)

    required = [
        "API_DB_HOST",
        "API_DB_PORT",
        "API_DB_NAME",
        "API_DB_USER",
        "API_DB_PASSWORD",
        "API_DB_SSLROOTCERT",
    ]

    missing = [name for name in required if not os.getenv(name)]

    if missing:
        raise ValueError(f"Missing database settings: {missing}")

    user = os.environ["API_DB_USER"]

    if not user.startswith("forecasting_reader."):
        raise ValueError("Backend must use the forecasting_reader role.")

    certificate = (
        BACKEND_DIR / os.environ["API_DB_SSLROOTCERT"]
    ).resolve()

    if not certificate.is_file():
        raise FileNotFoundError("Database SSL certificate was not found.")

    return {
        "host": os.environ["API_DB_HOST"],
        "port": int(os.environ["API_DB_PORT"]),
        "dbname": os.environ["API_DB_NAME"],
        "user": user,
        "password": os.environ["API_DB_PASSWORD"],
        "sslmode": "verify-full",
        "sslrootcert": str(certificate),
        "connect_timeout": 15,
        "application_name": "commodity_forecasting_api",
    }

@contextmanager
def connect_database():
    """Open a read-only transaction and close the connection afterward."""
    connection = psycopg2.connect(**get_connection_settings())

    try:
        connection.set_session(readonly=True)

        with connection:
            yield connection

    finally:
        connection.close()

def smoke_test():
    """Verify database connectivity and reader permissions."""
    with connect_database() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    CURRENT_USER,
                    current_setting('transaction_read_only'),
                    has_schema_privilege(
                        CURRENT_USER, 'forecasting', 'CREATE'
                    ),
                    has_table_privilege(
                        CURRENT_USER, 'public.runs', 'SELECT'
                    ),
                    has_table_privilege(
                        CURRENT_USER, 'public.model_versions', 'SELECT'
                    )
            """)

            role, readonly, can_create, can_read_runs, can_read_models = (
                cursor.fetchone()
            )

            cursor.execute("""
                SELECT
                    COUNT(*),
                    BOOL_AND(
                     has_table_privilege(CURRENT_USER, c.oid, 'SELECT')
                    ),
                    BOOL_OR(
                        has_any_column_privilege(
                            CURRENT_USER, c.oid, 'INSERT'
                        )
                        OR has_any_column_privilege(
                            CURRENT_USER, c.oid, 'UPDATE'
                        )
                        OR has_table_privilege(
                            CURRENT_USER, c.oid, 'DELETE'
                        )
                        OR has_table_privilege(
                            CURRENT_USER, c.oid, 'TRUNCATE'
                        )
                    )
                FROM pg_class c
                JOIN pg_namespace n
                    ON c.relnamespace = n.oid
                WHERE n.nspname = 'forecasting'
                    AND c.relkind IN ('r', 'p')
            """)

            table_count, can_read, can_write = cursor.fetchone()

            cursor.execute("SELECT COUNT(*) FROM forecasting.series")
            series_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM forecasting.forecast_runs")
            run_count = cursor.fetchone()[0]

    print(f"Current role: {role}")
    print(f"Read-only transaction: {readonly}")
    print(f"Accessible application tables: {table_count}")
    print(f"Read permission: {can_read}")
    print(f"Write permission: {can_write}")
    print(f"Schema creation permission: {can_create}")
    print(f"MLflow runs access: {can_read_runs}")
    print(f"MLflow model versions access: {can_read_models}")
    print(f"Forecasting series: {series_count:,}")
    print(f"Forecast runs: {run_count:,}")

    if not (
        role == "forecasting_reader"
        and readonly == "on"
        and table_count == 6
        and can_read
        and not can_write
        and not can_create
        and not can_read_runs
        and not can_read_models
    ):
        raise RuntimeError("Reader permission validation failed.")

    print("Backend database connection validation PASSED.")

if __name__ == "__main__":
    smoke_test()