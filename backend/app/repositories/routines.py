"""Repositorio de rutinas y de la asociación rutina-ejercicio."""
from datetime import date
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import DetalleRutina, Rutina

_DETAIL_FIELDS = {
    "dia_semana",
    "orden",
    "series",
    "reps_objetivo",
    "carga_objetivo",
    "unidad",
    "rir_objetivo",
    "descanso",
}


def _detail_payload(data: dict[str, Any], exercise_id: int) -> dict[str, Any]:
    payload = {key: data.get(key) for key in _DETAIL_FIELDS}
    payload["id_ejercicio"] = data.get("id_ejercicio", exercise_id)
    return payload


def create_routine(
    session: Session,
    *,
    user_id: int,
    nombre: str,
    estado: str = "Activa",
    version: int = 1,
    sesion_hoy: Optional[str] = None,
    semana_actual: int = 1,
    semanas_total: int = 1,
    objetivo: Optional[str] = None,
    fecha_inicio: Optional[date] = None,
    fecha_fin: Optional[date] = None,
    ejercicios: Optional[list[dict[str, Any]]] = None,
) -> Rutina:
    routine = Rutina(
        id_usuario=user_id,
        nombre=nombre,
        estado=estado,
        version=version,
        sesion_hoy=sesion_hoy,
        semana_actual=semana_actual,
        semanas_total=semanas_total,
        objetivo=objetivo,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    session.add(routine)
    session.flush()

    for exercise in ejercicios or []:
        detail = DetalleRutina(
            id_rutina=routine.id_rutina,
            **_detail_payload(exercise, exercise["id_ejercicio"]),
        )
        session.add(detail)
    session.flush()
    return routine


def get_routine(session: Session, routine_id: int) -> Optional[Rutina]:
    statement = (
        select(Rutina)
        .where(Rutina.id_rutina == routine_id)
        .options(selectinload(Rutina.detalles).selectinload(DetalleRutina.ejercicio))
    )
    return session.scalar(statement)


def get_routine_for_user(
    session: Session, user_id: int, routine_id: int
) -> Optional[Rutina]:
    statement = (
        select(Rutina)
        .where(Rutina.id_rutina == routine_id, Rutina.id_usuario == user_id)
        .options(selectinload(Rutina.detalles).selectinload(DetalleRutina.ejercicio))
    )
    return session.scalar(statement)


def list_routines_for_user(session: Session, user_id: int) -> list[Rutina]:
    statement = (
        select(Rutina)
        .where(Rutina.id_usuario == user_id)
        .options(selectinload(Rutina.detalles).selectinload(DetalleRutina.ejercicio))
        .order_by(Rutina.version.desc(), Rutina.creado_en.desc())
    )
    return list(session.scalars(statement))


def add_exercise_to_routine(
    session: Session,
    routine: Rutina,
    *,
    exercise_id: int,
    orden: int,
    series: int,
    reps_objetivo: int,
    dia_semana: Optional[int] = None,
    carga_objetivo: Optional[float] = None,
    unidad: Optional[str] = None,
    rir_objetivo: Optional[int] = None,
    descanso: Optional[int] = None,
) -> DetalleRutina:
    detail = DetalleRutina(
        id_rutina=routine.id_rutina,
        id_ejercicio=exercise_id,
        dia_semana=dia_semana,
        orden=orden,
        series=series,
        reps_objetivo=reps_objetivo,
        carga_objetivo=carga_objetivo,
        unidad=unidad,
        rir_objetivo=rir_objetivo,
        descanso=descanso,
    )
    session.add(detail)
    session.flush()
    return detail


def update_routine(session: Session, routine: Rutina, **data: Any) -> Rutina:
    for field, value in data.items():
        if hasattr(routine, field):
            setattr(routine, field, value)
    session.flush()
    return routine


def delete_routine(session: Session, routine: Rutina) -> None:
    session.delete(routine)
    session.flush()


def next_version_for_user(session: Session, user_id: int) -> int:
    statement = select(func.max(Rutina.version)).where(Rutina.id_usuario == user_id)
    current = session.scalar(statement)
    return int(current or 0) + 1


def deactivate_active_routines(
    session: Session, user_id: int, *, except_id: Optional[int] = None
) -> None:
    statement = select(Rutina).where(
        Rutina.id_usuario == user_id, Rutina.estado == "Activa"
    )
    if except_id is not None:
        statement = statement.where(Rutina.id_rutina != except_id)
    for routine in session.scalars(statement):
        routine.estado = "Archivada"
        if routine.fecha_fin is None:
            routine.fecha_fin = date.today()
    session.flush()
