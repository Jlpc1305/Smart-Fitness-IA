"""Repositorio del catálogo de ejercicios."""
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ejercicio


def create_exercise(
    session: Session,
    *,
    nombre: str,
    grupo_muscular: str,
    nivel: str,
    tipo_equipo: Optional[str] = None,
) -> Ejercicio:
    exercise = Ejercicio(
        nombre=nombre,
        grupo_muscular=grupo_muscular,
        nivel=nivel,
        tipo_equipo=tipo_equipo,
    )
    session.add(exercise)
    session.flush()
    return exercise


def get_exercise(session: Session, exercise_id: int) -> Optional[Ejercicio]:
    return session.get(Ejercicio, exercise_id)


def list_exercises(session: Session, grupo_muscular: Optional[str] = None) -> list[Ejercicio]:
    statement = select(Ejercicio).order_by(Ejercicio.nombre)
    if grupo_muscular:
        statement = statement.where(Ejercicio.grupo_muscular == grupo_muscular)
    return list(session.scalars(statement))


def update_exercise(session: Session, exercise: Ejercicio, **data) -> Ejercicio:
    for field, value in data.items():
        if hasattr(exercise, field):
            setattr(exercise, field, value)
    session.flush()
    return exercise


def delete_exercise(session: Session, exercise: Ejercicio) -> None:
    session.delete(exercise)
    session.flush()
