import logging

import psycopg
from fastapi import APIRouter, HTTPException, Request, status

from iot_common.database.connection import DATABASE_URL

from app.observability import health_logger

router = APIRouter(tags=["health"])


@router.get("/health")
def liveness():
    return {"status": "ok"}


@router.get("/health/ready")
def readiness(request: Request):
    try:
        with psycopg.connect(
            host=DATABASE_URL.host,
            port=DATABASE_URL.port,
            dbname=DATABASE_URL.database,
            user=DATABASE_URL.username,
            password=DATABASE_URL.password,
            connect_timeout=2,
            options="-c statement_timeout=2000",
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
    except Exception as exc:
        health_logger.warning(
            "readiness_database_unavailable",
            extra={"request_id": getattr(request.state, "request_id", "-"),
                   "error_type": type(exc).__name__},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable",
        ) from None
    return {"status": "ready"}
