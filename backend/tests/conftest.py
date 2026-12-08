"""Fixtures de integración para PostgreSQL.

Seguridad: las pruebas solo aceptan una base cuyo nombre termine en "_test"
y cuyo host sea local. Nunca truncan la base de desarrollo o producción.
"""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.config import TEST_DATABASE_URL
from app.db.base import Base
from app.models import *  # noqa: F401,F403  (registra todas las tablas)

BACKEND_DIR = Path(__file__).resolve().parent.parent
TEST_URL = make_url(TEST_DATABASE_URL)
TEST_ENGINE = None
TEST_SESSION_FACTORY = None


def _guard_test_database() -> None:
    if not TEST_URL.database or not TEST_URL.database.endswith("_test"):
        pytest.exit(
            "TEST_DATABASE_URL debe apuntar a una base terminada en _test. "
            "No se ejecutarán pruebas contra una base de producción.",
            returncode=2,
        )
    if TEST_URL.host not in {"localhost", "127.0.0.1", "::1"}:
        pytest.exit(
            "TEST_DATABASE_URL debe apuntar a localhost/127.0.0.1. "
            "No se ejecutarán pruebas contra un servidor remoto.",
            returncode=2,
        )


def _ensure_database() -> None:
    admin_url = TEST_URL.set(database="postgres")
    admin_engine = create_engine(
        admin_url,
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 3},
    )
    try:
        with admin_engine.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": TEST_URL.database},
            ).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{TEST_URL.database}"'))
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL no disponible para pruebas de integración: {exc}")
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session")
def migrated_database():
    _guard_test_database()
    _ensure_database()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.attributes["sqlalchemy_url"] = TEST_DATABASE_URL
    command.upgrade(config, "head")
    yield


@pytest.fixture(scope="session")
def test_engine(migrated_database):
    global TEST_ENGINE
    TEST_ENGINE = create_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )
    yield TEST_ENGINE
    TEST_ENGINE.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine):
    global TEST_SESSION_FACTORY
    TEST_SESSION_FACTORY = sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    return TEST_SESSION_FACTORY


def _truncate_all(engine) -> None:
    table_names = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(
            text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE")
        )


@pytest.fixture
def db_session(test_engine, session_factory):
    _truncate_all(test_engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
