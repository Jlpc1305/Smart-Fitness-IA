"""Repositorio de perfiles fitness."""
import json
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PerfilFitness


def _encode_preferences(value: Any) -> Optional[str]:
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def create_profile(session: Session, *, user_id: int, **data: Any) -> PerfilFitness:
    payload = dict(data)
    if "preferencias_ia" in payload:
        payload["preferencias_ia"] = _encode_preferences(payload["preferencias_ia"])
    profile = PerfilFitness(id_usuario=user_id, **payload)
    session.add(profile)
    session.flush()
    return profile


def get_profile_by_user(session: Session, user_id: int) -> Optional[PerfilFitness]:
    statement = select(PerfilFitness).where(PerfilFitness.id_usuario == user_id)
    return session.scalar(statement)


def update_profile(session: Session, profile: PerfilFitness, **data: Any) -> PerfilFitness:
    if "preferencias_ia" in data:
        data["preferencias_ia"] = _encode_preferences(data["preferencias_ia"])
    for field, value in data.items():
        if hasattr(profile, field):
            setattr(profile, field, value)
    session.flush()
    return profile


def delete_profile(session: Session, profile: PerfilFitness) -> None:
    session.delete(profile)
    session.flush()
