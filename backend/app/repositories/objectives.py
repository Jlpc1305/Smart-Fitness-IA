"""Repositorio de objetivos personales."""
from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ObjetivoPersonal


def create_objective(
    session: Session,
    *,
    user_id: int,
    tipo: str,
    descripcion: str,
    valor_objetivo: Optional[float] = None,
    unidad: Optional[str] = None,
    fecha_inicio: Optional[date] = None,
    fecha_objetivo: Optional[date] = None,
    estado: str = "activo",
) -> ObjetivoPersonal:
    payload = {
        "id_usuario": user_id,
        "tipo": tipo,
        "descripcion": descripcion,
        "valor_objetivo": valor_objetivo,
        "unidad": unidad,
        "fecha_objetivo": fecha_objetivo,
        "estado": estado,
    }
    if fecha_inicio is not None:
        payload["fecha_inicio"] = fecha_inicio
    objective = ObjetivoPersonal(**payload)
    session.add(objective)
    session.flush()
    return objective


def list_objectives(session: Session, user_id: int) -> list[ObjetivoPersonal]:
    statement = (
        select(ObjetivoPersonal)
        .where(ObjetivoPersonal.id_usuario == user_id)
        .order_by(ObjetivoPersonal.creado_en.desc())
    )
    return list(session.scalars(statement))


def get_objective(
    session: Session, user_id: int, objective_id: int
) -> Optional[ObjetivoPersonal]:
    statement = select(ObjetivoPersonal).where(
        ObjetivoPersonal.id_objetivo == objective_id,
        ObjetivoPersonal.id_usuario == user_id,
    )
    return session.scalar(statement)


def update_objective(
    session: Session, objective: ObjetivoPersonal, **data
) -> ObjetivoPersonal:
    for field, value in data.items():
        if hasattr(objective, field):
            setattr(objective, field, value)
    session.flush()
    return objective


def delete_objective(session: Session, objective: ObjetivoPersonal) -> None:
    session.delete(objective)
    session.flush()
