"""Configuración compartida de persistencia.

La URL se lee de DATABASE_URL y nunca se registra en logs con credenciales.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH)

DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://smartfitness:smartfitness@localhost:5432/smartfitness"
)


def normalize_database_url(url: str) -> str:
    """Acepta URLs estándar de PostgreSQL y fuerza el driver psycopg 3."""
    value = (url or "").strip()
    if value.startswith("postgres://"):
        value = "postgresql://" + value[len("postgres://") :]
    if value.startswith("postgresql://"):
        value = "postgresql+psycopg://" + value[len("postgresql://") :]
    return value


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL))
DATABASE_CONNECT_TIMEOUT = _env_int("DATABASE_CONNECT_TIMEOUT", 3)
DATABASE_POOL_SIZE = _env_int("DATABASE_POOL_SIZE", 5)
DATABASE_MAX_OVERFLOW = _env_int("DATABASE_MAX_OVERFLOW", 10)
DATABASE_POOL_RECYCLE = _env_int("DATABASE_POOL_RECYCLE", 1800)

# Autenticación por cookie. En producción sirve la API bajo HTTPS y activa
# AUTH_COOKIE_SECURE=true. Las cookies de sesión son HttpOnly; la de CSRF debe
# ser legible por el frontend para el patrón double-submit.
AUTH_SESSION_COOKIE = "sf_session"
AUTH_CSRF_COOKIE = "sf_csrf"
AUTH_SESSION_MINUTES = _env_int("AUTH_SESSION_MINUTES", 120)
AUTH_REMEMBER_DAYS = _env_int("AUTH_REMEMBER_DAYS", 7)
AUTH_COOKIE_SECURE = _env_bool("AUTH_COOKIE_SECURE", False)
_AUTH_SAMESITE = os.getenv("AUTH_COOKIE_SAMESITE", "lax").strip().lower()
AUTH_COOKIE_SAMESITE = (
    _AUTH_SAMESITE if _AUTH_SAMESITE in {"lax", "strict", "none"} else "lax"
)


def get_test_database_url() -> str:
    """URL aislada para pruebas; por defecto añade _test al nombre de la base."""
    explicit = os.getenv("TEST_DATABASE_URL", "").strip()
    if explicit:
        return normalize_database_url(explicit)
    base = make_url(DATABASE_URL)
    if not base.database:
        raise RuntimeError("DATABASE_URL debe incluir el nombre de la base de datos")
    return base.set(database=f"{base.database}_test").render_as_string(
        hide_password=False
    )


TEST_DATABASE_URL = get_test_database_url()
