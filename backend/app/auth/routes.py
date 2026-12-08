"""Rutas HTTP de autenticación y perfil autenticado."""
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.dependencies import get_current_session, get_current_user, require_csrf
from app.auth.schemas import (
    AuthResponse,
    LoginRequest,
    ProfileUpdate,
    RegisterRequest,
)
from app.config import (
    AUTH_COOKIE_SAMESITE,
    AUTH_COOKIE_SECURE,
    AUTH_CSRF_COOKIE,
    AUTH_SESSION_COOKIE,
)
from app.db.session import get_db
from app.models import SesionUsuario, Usuario
from app.repositories import sessions as sessions_repository

router = APIRouter(prefix="/api/auth", tags=["auth"])
profile_router = APIRouter(prefix="/api", tags=["profile"])

_COOKIE_SECURE = AUTH_COOKIE_SECURE or AUTH_COOKIE_SAMESITE == "none"


def _set_auth_cookies(
    response: Response, token: str, csrf_token: str, max_age: int
) -> None:
    response.set_cookie(
        AUTH_SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=_COOKIE_SECURE,
        samesite=AUTH_COOKIE_SAMESITE,
        path="/",
    )
    # La cookie CSRF no es HttpOnly por diseño: el frontend debe enviarla en
    # X-CSRF-Token (patrón double-submit). No contiene la sesión.
    response.set_cookie(
        AUTH_CSRF_COOKIE,
        csrf_token,
        max_age=max_age,
        httponly=False,
        secure=_COOKIE_SECURE,
        samesite=AUTH_COOKIE_SAMESITE,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    for name in (AUTH_SESSION_COOKIE, AUTH_CSRF_COOKIE):
        response.delete_cookie(
            name,
            path="/",
            secure=_COOKIE_SECURE,
            samesite=AUTH_COOKIE_SAMESITE,
        )


def _max_age(expires_at: datetime) -> int:
    remaining = (expires_at - datetime.now(timezone.utc)).total_seconds()
    return max(1, int(remaining))


@router.post(
    "/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        user = service.create_account(db, payload)
        auth_session, token, csrf_token, expires_at = service.issue_session(
            db, user, remember=payload.remember
        )
        db.commit()
        db.refresh(user)
    except service.DuplicateEmailError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta con ese correo electrónico.",
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se pudo crear la cuenta porque el correo ya está registrado.",
        )

    _set_auth_cookies(response, token, csrf_token, _max_age(expires_at))
    response.headers["Cache-Control"] = "no-store"
    return {
        "user": service.user_to_dict(user),
        "expires_at": expires_at,
    }


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
):
    try:
        user = service.authenticate(db, str(payload.email), payload.password)
    except service.InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
        )

    auth_session, token, csrf_token, expires_at = service.issue_session(
        db, user, remember=payload.remember
    )
    db.commit()
    db.refresh(user)

    _set_auth_cookies(response, token, csrf_token, _max_age(expires_at))
    response.headers["Cache-Control"] = "no-store"
    return {
        "user": service.user_to_dict(user),
        "expires_at": expires_at,
    }


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    auth_session: Annotated[SesionUsuario, Depends(get_current_session)],
    _: Annotated[None, Depends(require_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    sessions_repository.revoke_session(db, auth_session)
    db.commit()
    _clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/me", response_model=AuthResponse)
def me(
    response: Response,
    user: Annotated[Usuario, Depends(get_current_user)],
):
    response.headers["Cache-Control"] = "no-store"
    return {"user": service.user_to_dict(user), "expires_at": None}


@profile_router.get("/profile", response_model=AuthResponse)
def get_profile(
    response: Response,
    user: Annotated[Usuario, Depends(get_current_user)],
):
    response.headers["Cache-Control"] = "no-store"
    return {"user": service.user_to_dict(user), "expires_at": None}


@profile_router.put("/profile", response_model=AuthResponse)
def put_profile(
    payload: ProfileUpdate,
    response: Response,
    user: Annotated[Usuario, Depends(get_current_user)],
    _: Annotated[None, Depends(require_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        user = service.update_profile(db, user, payload)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se pudo actualizar el perfil con esos datos.",
        )

    response.headers["Cache-Control"] = "no-store"
    return {"user": service.user_to_dict(user), "expires_at": None}
