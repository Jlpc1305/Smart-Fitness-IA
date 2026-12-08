"""Repositorio de sesiones de autenticación."""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import SesionUsuario


def create_session(
    session: Session,
    *,
    user_id: int,
    token_hash: str,
    csrf_hash: str,
    expires_at: datetime,
) -> SesionUsuario:
    auth_session = SesionUsuario(
        id_usuario=user_id,
        token_hash=token_hash,
        csrf_hash=csrf_hash,
        expira_en=expires_at,
    )
    session.add(auth_session)
    session.flush()
    return auth_session


def get_active_session(session: Session, token_hash: str) -> Optional[SesionUsuario]:
    """Devuelve solo sesiones no revocadas y no expiradas, con su usuario."""
    statement = (
        select(SesionUsuario)
        .options(joinedload(SesionUsuario.usuario))
        .where(
            SesionUsuario.token_hash == token_hash,
            SesionUsuario.revocado_en.is_(None),
            SesionUsuario.expira_en > func.now(),
        )
    )
    return session.scalar(statement)


def revoke_session(session: Session, auth_session: SesionUsuario) -> None:
    auth_session.revocado_en = datetime.now(timezone.utc)
    session.flush()


def revoke_all_for_user(session: Session, user_id: int) -> None:
    sessions = session.scalars(
        select(SesionUsuario).where(
            SesionUsuario.id_usuario == user_id,
            SesionUsuario.revocado_en.is_(None),
        )
    )
    now = datetime.now(timezone.utc)
    for auth_session in sessions:
        auth_session.revocado_en = now
    session.flush()
