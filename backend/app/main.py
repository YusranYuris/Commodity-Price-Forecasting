# Entry point for the commodity price forecasting API.

import os
import logging

import psycopg2
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.database import connect_database
from app.routes import router

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Commodity Price Forecasting API",
    version="1.0.0",
)

app.include_router(router)

# Backend Server Health Check (To check whether server is running or not)
@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status" : "ok"}

# Database Connection Health Check (To check whether the server can access the database)
@app.get("/health/db", tags=["Health"])
def database_health_check() -> dict[str, str]:
    try:
        with connect_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()

    except (psycopg2.Error, ValueError, OSError) as exc:
        logger.warning(
            "Database health check failed: %s",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from None

    return {
        "status": "ok",
        "database": "connected",
    }

# Handle database connection failures without exposing credentials
@app.exception_handler(psycopg2.OperationalError)
@app.exception_handler(psycopg2.InterfaceError)
async def database_error_handler(request: Request, exc: Exception):
    logger.warning(
        "Database connection failed: %s",
        type(exc).__name__,
    )

    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable"},
    )

# Return the deployed application version
@app.get("/version", tags=["Health"])
def get_version() -> dict[str, str]:
    return {
        "version": app.version,
        "commit": os.getenv("APP_GIT_SHA", "local"),
    }