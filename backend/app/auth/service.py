"""Servicio de cuentas, credenciales y sesiones."""
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.auth import security
from app.auth.schemas import ProfileUpdate, RegisterRequest
from app.config import AUTH_REMEMBER_DAYS, AUTH_SESSION_MINUTES
from app.models import PerfilFitness, SesionUsuario, Usuario
from app.repositories import profiles, sessions, users


class DuplicateEmailError(Exception):
    """El correo ya está registrado."""


class InvalidCredentialsError(Exception):
    """Credenciales incorrectas o usuario inexistente."""


def _decode_preferences(value: Optional[str]) -> Optional[dict[str, Any]]:
    if not value:
        return None
    try:
        decoded = json.loads(value)
    except (TypeError, ValueError):
        return None
    return decoded if isinstance(decoded, dict) else None


def user_to_dict(user: Usuario) -> dict[str, Any]:
    """Serializa usuario y perfil sin exponer password_hash."""
    profile: Optional[PerfilFitness] = user.perfil
    return {
        "id_usuario": user.id_usuario,
        "nombre": user.nombre,
        "email": user.email,
        "fecha_registro": user.fecha_registro,
        "edad": profile.edad if profile else None,
        "estatura": profile.estatura if profile else None,
        "peso_actual": profile.peso_actual if profile else None,
        "nivel_condicion": profile.nivel_condicion if profile else None,
        "objetivo_principal": profile.objetivo_principal if profile else None,
        "frecuencia_semana": profile.frecuencia_semana if profile else None,
        "tiempo_sesion": profile.tiempo_sesion if profile else None,
        "equipamiento": profile.equipamiento if profile else None,
        "preferencias_ia": _decode_preferences(profile.preferencias_ia)
        if profile
        else None,
    }


def create_account(session: Session, payload: RegisterRequest) -> Usuario:
    email = str(payload.email).strip().lower()
    if users.get_user_by_email(session, email) is not None:
        raise DuplicateEmailError

    user = users.create_user(
        session,
        nombre=payload.nombre,
        email=email,
        password_hash=security.hash_password(payload.password),
    )
    profiles.create_profile(
        session,
        user_id=user.id_usuario,
        edad=payload.edad,
        estatura=payload.estatura,
        peso_actual=payload.peso_actual,
        nivel_condicion=payload.nivel_condicion or "Principiante",
        objetivo_principal=payload.objetivo_principal or "Mejorar condición",
        frecuencia_semana=payload.frecuencia_semana,
        tiempo_sesion=payload.tiempo_sesion,
        equipamiento=payload.equipamiento,
        preferencias_ia=payload.preferencias_ia,
    )
    return user


def authenticate(session: Session, email: str, password: str) -> Usuario:
    user = users.get_user_by_email(session, email)
    if user is None or not security.verify_password(password, user.password_hash):
        raise InvalidCredentialsError
    if security.password_needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)
    return user


def issue_session(
    session: Session, user: Usuario, *, remember: bool
) -> tuple[SesionUsuario, str, str, datetime]:
    """Crea una sesión opaca y devuelve (fila, token, token_csrf, expiración)."""
    token = security.generate_token()
    csrf_token = security.generate_token()
    ttl = (
        timedelta(days=AUTH_REMEMBER_DAYS)
        if remember
        else timedelta(minutes=AUTH_SESSION_MINUTES)
    )
    expires_at = datetime.now(timezone.utc) + ttl
    auth_session = sessions.create_session(
        session,
        user_id=user.id_usuario,
        token_hash=security.hash_token(token),
        csrf_hash=security.hash_token(csrf_token),
        expires_at=expires_at,
    )
    return auth_session, token, csrf_token, expires_at


def update_profile(
    session: Session, user: Usuario, payload: ProfileUpdate
) -> Usuario:
    data = payload.model_dump(exclude_unset=True)
    name = data.pop("nombre", None)
    if name is not None:
        user.nombre = name.strip()

    profile = profiles.get_profile_by_user(session, user.id_usuario)
    if profile is None:
        profile = profiles.create_profile(
            session,
            user_id=user.id_usuario,
            nivel_condicion="Principiante",
            objetivo_principal="Mejorar condición",
        )

    profile_fields = {
        key: value
        for key, value in data.items()
        if key
        in {
            "edad",
            "estatura",
            "peso_actual",
            "nivel_condicion",
            "objetivo_principal",
            "frecuencia_semana",
            "tiempo_sesion",
            "equipamiento",
            "preferencias_ia",
        }
    }
    profiles.update_profile(session, profile, **profile_fields)
    return user
