"""Repositorio de usuarios. Nunca recibe contraseñas en texto plano."""
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Usuario


def create_user(
    session: Session, *, nombre: str, email: str, password_hash: str
) -> Usuario:
    """Crea un usuario; password_hash debe venir ya derivado (bcrypt/argon2)."""
    user = Usuario(
        nombre=nombre.strip(),
        email=email.strip().lower(),
        password_hash=password_hash,
    )
    session.add(user)
    session.flush()
    return user


def get_user(session: Session, user_id: int) -> Optional[Usuario]:
    return session.get(Usuario, user_id)


def get_user_by_email(session: Session, email: str) -> Optional[Usuario]:
    statement = select(Usuario).where(Usuario.email == email.strip().lower())
    return session.scalar(statement)


def update_user(
    session: Session,
    user: Usuario,
    *,
    nombre: Optional[str] = None,
    email: Optional[str] = None,
    password_hash: Optional[str] = None,
) -> Usuario:
    if nombre is not None:
        user.nombre = nombre.strip()
    if email is not None:
        user.email = email.strip().lower()
    if password_hash is not None:
        user.password_hash = password_hash
    session.flush()
    return user


def delete_user(session: Session, user: Usuario) -> None:
    session.delete(user)
    session.flush()
