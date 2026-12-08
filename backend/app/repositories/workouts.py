"""Repositorio de entrenamientos, series realizadas e historial."""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    AnalisisTecnica,
    DetalleEntrenamiento,
    Entrenamiento,
    SerieEntrenamiento,
)

_DETAIL_FIELDS = {
    "series_real",
    "reps_real",
    "carga_real",
    "rpe",
    "descanso_real",
}
_SERIES_FIELDS = {"numero_serie", "reps", "carga", "rpe", "descanso"}


def _workout_detail(data: dict[str, Any]) -> dict[str, Any]:
    payload = {key: data.get(key) for key in _DETAIL_FIELDS}
    payload["id_ejercicio"] = data["id_ejercicio"]
    return payload


def _series_payload(data: dict[str, Any]) -> dict[str, Any]:
    payload = {key: data.get(key) for key in _SERIES_FIELDS}
    if payload.get("numero_serie") is None:
        payload["numero_serie"] = 1
    if payload.get("reps") is None:
        payload["reps"] = 0
    return payload


def create_workout(
    session: Session,
    *,
    user_id: int,
    estado: str = "Completado",
    duracion_real: int = 0,
    fecha: Optional[datetime] = None,
    id_rutina: Optional[int] = None,
    client_request_id: Optional[str] = None,
    ejercicios: Optional[list[dict[str, Any]]] = None,
) -> Entrenamiento:
    payload: dict[str, Any] = {
        "id_usuario": user_id,
        "estado": estado,
        "duracion_real": duracion_real,
        "id_rutina": id_rutina,
        "client_request_id": client_request_id,
    }
    if fecha is not None:
        payload["fecha"] = fecha
    workout = Entrenamiento(**payload)
    session.add(workout)
    session.flush()

    for exercise in ejercicios or []:
        series = exercise.get("series") or []
        detail = DetalleEntrenamiento(
            id_entrenamiento=workout.id_entrenamiento,
            **_workout_detail(exercise),
        )
        session.add(detail)
        session.flush()
        for serie in series:
            session.add(
                SerieEntrenamiento(
                    id_detalle_entrenamiento=detail.id_detalle_entrenamiento,
                    **_series_payload(serie),
                )
            )
    session.flush()
    return workout


def _history_options():
    return (
        selectinload(Entrenamiento.detalles).selectinload(
            DetalleEntrenamiento.series
        ),
        selectinload(Entrenamiento.detalles).selectinload(
            DetalleEntrenamiento.ejercicio
        ),
    )


def get_workout(session: Session, workout_id: int) -> Optional[Entrenamiento]:
    statement = (
        select(Entrenamiento)
        .where(Entrenamiento.id_entrenamiento == workout_id)
        .options(*_history_options())
    )
    return session.scalar(statement)


def get_workout_for_user(
    session: Session, user_id: int, workout_id: int
) -> Optional[Entrenamiento]:
    statement = (
        select(Entrenamiento)
        .where(
            Entrenamiento.id_entrenamiento == workout_id,
            Entrenamiento.id_usuario == user_id,
        )
        .options(*_history_options())
    )
    return session.scalar(statement)


def get_workout_by_request_id(
    session: Session, user_id: int, client_request_id: str
) -> Optional[Entrenamiento]:
    statement = (
        select(Entrenamiento)
        .where(
            Entrenamiento.id_usuario == user_id,
            Entrenamiento.client_request_id == client_request_id,
        )
        .options(*_history_options())
    )
    return session.scalar(statement)


def list_workout_history(
    session: Session, user_id: int, *, limit: int = 50, offset: int = 0
) -> list[Entrenamiento]:
    statement = (
        select(Entrenamiento)
        .where(Entrenamiento.id_usuario == user_id)
        .options(*_history_options())
        .order_by(Entrenamiento.fecha.desc(), Entrenamiento.id_entrenamiento.desc())
        .limit(max(1, min(limit, 200)))
        .offset(max(0, offset))
    )
    return list(session.scalars(statement))


def count_workout_history(session: Session, user_id: int) -> int:
    statement = select(func.count(Entrenamiento.id_entrenamiento)).where(
        Entrenamiento.id_usuario == user_id
    )
    return int(session.scalar(statement) or 0)


def update_workout(
    session: Session, workout: Entrenamiento, **data: Any
) -> Entrenamiento:
    for field, value in data.items():
        if hasattr(workout, field):
            setattr(workout, field, value)
    session.flush()
    return workout


def delete_workout(session: Session, workout: Entrenamiento) -> None:
    session.delete(workout)
    session.flush()


def add_technique_analysis(
    session: Session,
    *,
    workout_id: int,
    exercise_id: int,
    score_tecnica: Optional[float] = None,
    confianza: Optional[float] = None,
    errores_detectados: Optional[str] = None,
    recomendacion: Optional[str] = None,
) -> AnalisisTecnica:
    analysis = AnalisisTecnica(
        id_entrenamiento=workout_id,
        id_ejercicio=exercise_id,
        score_tecnica=score_tecnica,
        confianza=confianza,
        errores_detectados=errores_detectados,
        recomendacion=recomendacion,
    )
    session.add(analysis)
    session.flush()
    return analysis
