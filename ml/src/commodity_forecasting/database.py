# Manage secure PostgreSQL connections for the forecasting application.

import os

from contextlib import contextmanager
from pathlib import Path

import psycopg2
from dotenv import load_dotenv


# Read connection settings without exposing credentials.
def get_connection_settings():

    load_dotenv(Path(".env"), override=False)

    required = [
        "FORECAST_DB_HOST",
        "FORECAST_DB_PORT",
        "FORECAST_DB_NAME",
        "FORECAST_DB_USER",
        "FORECAST_DB_PASSWORD",
        "FORECAST_DB_SSLROOTCERT",
    ]

    missing = [
        name
        for name in required
        if not os.getenv(name)
    ]

    if missing:
        raise ValueError(
            f"Missing database settings: {missing}"
        )

    certificate = Path(
        os.environ["FORECAST_DB_SSLROOTCERT"]
    ).resolve()

    if not certificate.is_file():
        raise FileNotFoundError(
            "Database SSL certificate not found."
        )

    return {
        "host": os.environ["FORECAST_DB_HOST"],
        "port": int(os.environ["FORECAST_DB_PORT"]),
        "dbname": os.environ["FORECAST_DB_NAME"],
        "user": os.environ["FORECAST_DB_USER"],
        "password": os.environ["FORECAST_DB_PASSWORD"],
        "sslmode": "verify-full",
        "sslrootcert": str(certificate),
        "connect_timeout": 15,
        "application_name": "commodity_forecasting",
    }


# Commit successful transactions and roll back failed transactions.
@contextmanager
def connect_database():

    connection = psycopg2.connect(
        **get_connection_settings()
    )

    try:
        with connection:
            yield connection

    finally:
        connection.close()


# Verify the writer connection and its access boundaries.
def smoke_test():

    with connect_database() as connection:

        with connection.cursor() as cursor:

            cursor.execute("""
                SELECT
                    CURRENT_USER,
                    has_schema_privilege(
                        CURRENT_USER,
                        'forecasting',
                        'USAGE'
                    ),
                    has_table_privilege(
                        CURRENT_USER,
                        'forecasting.price_observations',
                        'SELECT'
                    ),
                    has_table_privilege(
                        CURRENT_USER,
                        'forecasting.price_observations',
                        'INSERT'
                    ),
                    has_table_privilege(
                        CURRENT_USER,
                        'forecasting.price_observations',
                        'DELETE'
                    ),
                    has_schema_privilege(
                        CURRENT_USER,
                        'forecasting',
                        'CREATE'
                    )
            """)

            (
                role,
                schema_access,
                can_read,
                can_insert,
                can_delete,
                can_create,
            ) = cursor.fetchone()

            cursor.execute("""
                SELECT EXISTS (
                    SELECT 1
                    FROM pg_class c
                    JOIN pg_namespace n
                        ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
                      AND (
                          has_table_privilege(
                              CURRENT_USER, c.oid, 'SELECT'
                          )
                          OR has_table_privilege(
                              CURRENT_USER, c.oid, 'INSERT'
                          )
                          OR has_table_privilege(
                              CURRENT_USER, c.oid, 'UPDATE'
                          )
                          OR has_table_privilege(
                              CURRENT_USER, c.oid, 'DELETE'
                          )
                      )
                )
            """)

            public_access = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*)
                FROM forecasting.price_observations
            """)

            observation_count = cursor.fetchone()[0]

    print("\nDATABASE CONNECTION TEST")
    print("=" * 45)
    print(f"Connected role: {role}")
    print(f"Forecasting schema access: {schema_access}")
    print(f"Read access: {can_read}")
    print(f"Insert access: {can_insert}")
    print(f"Delete access: {can_delete}")
    print(f"Schema create access: {can_create}")
    print(f"Public table access: {public_access}")
    print(f"Stored observations: {observation_count}")

    if not (
        role == "forecasting_writer"
        and schema_access
        and can_read
        and can_insert
        and not can_delete
        and not can_create
        and not public_access
    ):
        raise RuntimeError(
            "Database access validation failed."
        )

    print("\nDatabase connection validation PASSED.")


if __name__ == "__main__":
    smoke_test()