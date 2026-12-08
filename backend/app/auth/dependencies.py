"""Dependencias FastAPI para sesiones y CSRF."""
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth import security
from app.config import AUTH_CSRF_COOKIE, AUTH_SESSION_COOKIE
from app.db.session import get_db
from app.models import SesionUsuario, Usuario
from app.repositories import sessions as sessions_repository


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Tu sesión no es válida o ha expirado. Inicia sesión de nuevo.",
        headers={"WWW-Authenticate": "Cookie"},
    )


def get_current_session(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> SesionUsuario:
    token = request.cookies.get(AUTH_SESSION_COOKIE, "")
    if not token:
        raise _unauthorized()
    auth_session = sessions_repository.get_active_session(
        db, security.hash_token(token)
    )
    if auth_session is None:
        raise _unauthorized()
    return auth_session


def get_current_user(
    auth_session: Annotated[SesionUsuario, Depends(get_current_session)],
) -> Usuario:
    return auth_session.usuario


def require_csrf(
    request: Request,
    auth_session: Annotated[SesionUsuario, Depends(get_current_session)],
) -> None:
    """Double-submit cookie + hash ligado a la sesión."""
    header_token = request.headers.get("X-CSRF-Token", "")
    cookie_token = request.cookies.get(AUTH_CSRF_COOKIE, "")
    if not header_token or not cookie_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Falta el token CSRF.",
        )
    if not security.constant_time_equal(header_token, cookie_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF inválido.",
        )
    if not security.constant_time_equal(
        security.hash_token(header_token), auth_session.csrf_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF no corresponde a esta sesión.",
        )
