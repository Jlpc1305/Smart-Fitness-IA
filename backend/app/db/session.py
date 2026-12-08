"""Motor, fábrica de sesiones y ciclo de vida de la conexión a PostgreSQL."""
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import (
    DATABASE_CONNECT_TIMEOUT,
    DATABASE_MAX_OVERFLOW,
    DATABASE_POOL_RECYCLE,
    DATABASE_POOL_SIZE,
    DATABASE_URL,
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=DATABASE_POOL_SIZE,
    max_overflow=DATABASE_MAX_OVERFLOW,
    pool_recycle=DATABASE_POOL_RECYCLE,
    connect_args={"connect_timeout": DATABASE_CONNECT_TIMEOUT},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transacción explícita: commit al salir bien, rollback ante cualquier error."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    """Dependencia de FastAPI para futuras rutas autenticadas de la fase 2B.

    No confirma automáticamente: el repositorio o el servicio que use la sesión
    decide cuándo cerrar la transacción.
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
