"""Comprobación de salud de PostgreSQL sin exponer credenciales."""
import logging
import time

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import engine

logger = logging.getLogger("smartfitness.database")


def check_database() -> dict:
    started = time.perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {
            "configured": True,
            "connected": True,
            "dialect": engine.dialect.name,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }
    except SQLAlchemyError as exc:
        logger.warning("PostgreSQL no disponible: %s", exc.__class__.__name__)
        return {
            "configured": True,
            "connected": False,
            "dialect": engine.dialect.name,
            "detail": "No se pudo conectar a PostgreSQL.",
        }
