"""Utilidades criptográficas de autenticación."""
import hashlib
import hmac
import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Argon2id con parámetros conservadores para un servidor de desarrollo/producción
# pequeño. Pueden aumentarse si el hardware lo permite.
_hasher = PasswordHasher(
    type=Type.ID,
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except (VerificationError, InvalidHashError):
        return True


def generate_token() -> str:
    """Token opaco de alta entropía para cookie de sesión o CSRF."""
    return secrets.token_urlsafe(48)


def hash_token(value: str) -> str:
    """SHA-256 hexadecimal; nunca se guarda el token original en PostgreSQL."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def constant_time_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)
