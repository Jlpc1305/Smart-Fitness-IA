"""Servicio de rutinas, entrenamientos y métricas calculadas.

Toda consulta se filtra por el id_usuario de la sesión autenticada. El
servicio nunca acepta un id_usuario enviado por el cliente.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DetalleRutina, Ejercicio, Entrenamiento, Rutina, Usuario
from app.personal.schemas import (
    ProgressSummaryResponse,
    RoutineCreate,
    RoutineExerciseInput,
    RoutineUpdate,
    WorkoutCreate,
)
from app.repositories import exercises as exercises_repository
from app.repositories import profiles, routines as routines_repository
from app.repositories import workouts as workouts_repository


class ResourceNotFoundError(Exception):
    """El recurso no existe o no pertenece al usuario autenticado."""


class InvalidPersonalDataError(Exception):
    """Los datos no son coherentes con el catálogo o la rutina indicada."""


def _number(value: Any) -> Optional[float]:
    if value is None:
        return None
    return float(value)


def _round(value: float, digits: int = 2) -> float:
    return round(float(value), digits)


def normalize_exercise_name(value: str) -> str:
    """Normaliza nombre para resolver el catálogo sin duplicar identidades."""
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _exercise_catalog(session: Session) -> dict[str, Ejercicio]:
    catalog: dict[str, Ejercicio] = {}
    for exercise in exercises_repository.list_exercises(session):
        catalog.setdefault(normalize_exercise_name(exercise.nombre), exercise)
    return catalog


def _resolve_exercises(
    session: Session, items: list[RoutineExerciseInput]
) -> list[tuple[Ejercicio, RoutineExerciseInput]]:
    """Resuelve cada ejercicio por id de catálogo o por nombre normalizado.

    Los identificadores temporales tipo "ia-*" nunca llegan aquí: Pydantic los
    rechaza en el campo numérico. Si el id no existe se resuelve por nombre.
    """
    catalog = _exercise_catalog(session)
    resolved: list[tuple[Ejercicio, RoutineExerciseInput]] = []

    for item in items:
        exercise = None
        if item.id_ejercicio is not None:
            exercise = exercises_repository.get_exercise(session, item.id_ejercicio)

        if exercise is None:
            key = normalize_exercise_name(item.nombre)
            exercise = catalog.get(key)
            if exercise is None:
                exercise = exercises_repository.create_exercise(
                    session,
                    nombre=item.nombre.strip()[:120],
                    grupo_muscular=(item.grupo_muscular or "General").strip()[:80],
                    nivel=(item.nivel or "Intermedio").strip()[:30],
                    tipo_equipo=(item.tipo_equipo or "").strip()[:80] or None,
                )
                catalog[key] = exercise

        resolved.append((exercise, item))
    return resolved


def routine_to_dict(routine: Rutina) -> dict[str, Any]:
    details = sorted(
        routine.detalles or [],
        key=lambda detail: (
            detail.dia_semana if detail.dia_semana is not None else 0,
            detail.orden if detail.orden is not None else 0,
            detail.id_detalle_rutina,
        ),
    )
    return {
        "id_rutina": routine.id_rutina,
        "nombre": routine.nombre,
        "version": routine.version,
        "estado": routine.estado,
        "sesion_hoy": routine.sesion_hoy,
        "semana_actual": routine.semana_actual or 1,
        "semanas_total": routine.semanas_total or 1,
        "objetivo": routine.objetivo,
        "fecha_inicio": routine.fecha_inicio,
        "fecha_fin": routine.fecha_fin,
        "creado_en": routine.creado_en,
        "ejercicios": [
            {
                "id_ejercicio": detail.id_ejercicio,
                "nombre": detail.ejercicio.nombre if detail.ejercicio else "",
                "grupo_muscular": (
                    detail.ejercicio.grupo_muscular if detail.ejercicio else ""
                ),
                "orden": detail.orden,
                "dia_semana": detail.dia_semana,
                "series": detail.series,
                "reps_objetivo": detail.reps_objetivo,
                "carga_objetivo": _number(detail.carga_objetivo),
                "unidad": detail.unidad or "kg",
                "rir_objetivo": detail.rir_objetivo,
                "descanso": detail.descanso,
            }
            for detail in details
        ],
    }


def create_routine(
    session: Session, user: Usuario, payload: RoutineCreate
) -> Rutina:
    resolved = _resolve_exercises(session, payload.ejercicios)
    activate = payload.estado.strip().lower() == "activa"

    if activate:
        routines_repository.deactivate_active_routines(session, user.id_usuario)

    version = routines_repository.next_version_for_user(session, user.id_usuario)
    routine = routines_repository.create_routine(
        session,
        user_id=user.id_usuario,
        nombre=payload.nombre.strip(),
        estado=payload.estado.strip() or "Activa",
        version=version,
        sesion_hoy=(payload.sesion_hoy or payload.nombre).strip()[:120],
        semana_actual=payload.semana_actual,
        semanas_total=payload.semanas_total,
        objetivo=(payload.objetivo or "").strip()[:100] or None,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
        ejercicios=[
            {
                "id_ejercicio": exercise.id_ejercicio,
                "dia_semana": item.dia_semana,
                "orden": item.orden,
                "series": item.series,
                "reps_objetivo": item.reps_objetivo,
                "carga_objetivo": item.carga_objetivo,
                "unidad": item.unidad.strip()[:30] or "kg",
                "rir_objetivo": item.rir_objetivo,
                "descanso": item.descanso,
            }
            for exercise, item in resolved
        ],
    )
    session.flush()
    return routine


def _apply_routine_fields(routine: Rutina, payload: RoutineUpdate) -> None:
    data = payload.model_dump(exclude_unset=True, exclude={"ejercicios"})
    for field in (
        "nombre",
        "sesion_hoy",
        "objetivo",
        "semana_actual",
        "semanas_total",
        "estado",
        "fecha_inicio",
        "fecha_fin",
    ):
        if field in data and data[field] is not None:
            value = data[field]
            if isinstance(value, str):
                value = value.strip()
            setattr(routine, field, value)


def update_routine(
    session: Session, user: Usuario, routine_id: int, payload: RoutineUpdate
) -> Rutina:
    routine = routines_repository.get_routine_for_user(
        session, user.id_usuario, routine_id
    )
    if routine is None:
        raise ResourceNotFoundError

    resolved = (
        _resolve_exercises(session, payload.ejercicios)
        if payload.ejercicios is not None
        else None
    )
    _apply_routine_fields(routine, payload)

    if (routine.estado or "").strip().lower() == "activa":
        routines_repository.deactivate_active_routines(
            session, user.id_usuario, except_id=routine.id_rutina
        )

    if resolved is not None:
        for detail in list(routine.detalles):
            session.delete(detail)
        session.flush()
        for exercise, item in resolved:
            routines_repository.add_exercise_to_routine(
                session,
                routine,
                exercise_id=exercise.id_ejercicio,
                orden=item.orden,
                series=item.series,
                reps_objetivo=item.reps_objetivo,
                dia_semana=item.dia_semana,
                carga_objetivo=item.carga_objetivo,
                unidad=item.unidad.strip()[:30] or "kg",
                rir_objetivo=item.rir_objetivo,
                descanso=item.descanso,
            )
            session.flush()
        session.expire(routine, ["detalles"])

    session.flush()
    return routine


def list_routines(session: Session, user: Usuario) -> list[Rutina]:
    return routines_repository.list_routines_for_user(session, user.id_usuario)


def get_routine(session: Session, user: Usuario, routine_id: int) -> Rutina:
    routine = routines_repository.get_routine_for_user(
        session, user.id_usuario, routine_id
    )
    if routine is None:
        raise ResourceNotFoundError
    return routine


def _workout_metrics(workout: Entrenamiento) -> tuple[float, int, Optional[float], Optional[float]]:
    """Devuelve (volumen, reps, carga media por repetición, RPE medio).

    Volumen = Σ(reps × carga). Si existen series individuales se usan esas;
    si no, se usa el agregado del detalle (series_real × reps_real × carga_real).
    La carga media es volumen/reps, no un porcentaje inventado.
    """
    volume = 0.0
    reps_total = 0
    rpe_values: list[float] = []

    for detail in workout.detalles or []:
        sets = detail.series or []
        if sets:
            for item in sets:
                reps = int(item.reps or 0)
                carga = float(item.carga or 0)
                volume += reps * carga
                reps_total += reps
                if item.rpe is not None:
                    rpe_values.append(float(item.rpe))
        else:
            reps = int(detail.reps_real or 0)
            carga = float(detail.carga_real or 0)
            series = int(detail.series_real or 0)
            volume += reps * carga * series
            reps_total += reps * series
            if detail.rpe is not None:
                rpe_values.append(float(detail.rpe))

    average_load = (volume / reps_total) if reps_total > 0 else None
    average_rpe = (sum(rpe_values) / len(rpe_values)) if rpe_values else None
    return volume, reps_total, average_load, average_rpe


def workout_to_dict(workout: Entrenamiento) -> dict[str, Any]:
    volume, _, _, average_rpe = _workout_metrics(workout)
    details = workout.detalles or []
    return {
        "id_entrenamiento": workout.id_entrenamiento,
        "id_rutina": workout.id_rutina,
        "rutina_nombre": workout.rutina.nombre if workout.rutina else None,
        "sesion_hoy": workout.rutina.sesion_hoy if workout.rutina else None,
        "fecha": workout.fecha,
        "duracion_real": int(workout.duracion_real or 0),
        "estado": workout.estado,
        "ejercicios_count": len(details),
        "rpe_promedio": _round(average_rpe, 1) if average_rpe is not None else None,
        "volumen": _round(volume, 2),
        "ejercicios": [
            {
                "id_ejercicio": detail.id_ejercicio,
                "nombre": detail.ejercicio.nombre if detail.ejercicio else "",
                "series_real": detail.series_real,
                "reps_real": detail.reps_real,
                "carga_real": _number(detail.carga_real),
                "rpe": _number(detail.rpe),
                "descanso_real": detail.descanso_real,
                "series": [
                    {
                        "numero_serie": item.numero_serie,
                        "reps": item.reps,
                        "carga": _number(item.carga),
                        "rpe": _number(item.rpe),
                        "descanso": item.descanso,
                    }
                    for item in (detail.series or [])
                ],
            }
            for detail in details
        ],
    }


def create_workout(
    session: Session, user: Usuario, payload: WorkoutCreate
) -> tuple[Entrenamiento, bool]:
    """Crea el entrenamiento. Devuelve (entrenamiento, duplicado).

    La clave idempotente se comprueba antes y también está protegida por un
    índice único parcial en PostgreSQL para tolerar dos solicitudes simultáneas.
    """
    if payload.client_request_id:
        existing = workouts_repository.get_workout_by_request_id(
            session, user.id_usuario, payload.client_request_id
        )
        if existing is not None:
            return existing, True

    if payload.id_rutina is not None:
        routine = routines_repository.get_routine_for_user(
            session, user.id_usuario, payload.id_rutina
        )
        if routine is None:
            raise InvalidPersonalDataError(
                "La rutina indicada no existe o no pertenece a tu cuenta."
            )

    for item in payload.ejercicios:
        if exercises_repository.get_exercise(session, item.id_ejercicio) is None:
            raise InvalidPersonalDataError(
                f"El ejercicio {item.id_ejercicio} no existe en el catálogo."
            )

    exercises_payload = []
    for item in payload.ejercicios:
        sets = [
            {
                "numero_serie": index + 1,
                "reps": serie.reps,
                "carga": serie.carga,
                "rpe": serie.rpe,
                "descanso": serie.descanso,
            }
            for index, serie in enumerate(item.series)
        ]
        exercises_payload.append(
            {
                "id_ejercicio": item.id_ejercicio,
                "series_real": item.series_real or len(sets),
                "reps_real": item.reps_real,
                "carga_real": item.carga_real,
                "rpe": item.rpe,
                "descanso_real": item.descanso_real,
                "series": sets,
            }
        )

    workout = workouts_repository.create_workout(
        session,
        user_id=user.id_usuario,
        estado=payload.estado.strip() or "Completado",
        duracion_real=payload.duracion_real,
        fecha=payload.fecha,
        id_rutina=payload.id_rutina,
        client_request_id=payload.client_request_id,
        ejercicios=exercises_payload,
    )
    session.flush()
    return workout, False


def list_workouts(
    session: Session, user: Usuario, *, limit: int = 50, offset: int = 0
) -> list[Entrenamiento]:
    return workouts_repository.list_workout_history(
        session, user.id_usuario, limit=limit, offset=offset
    )


def get_workout(session: Session, user: Usuario, workout_id: int) -> Entrenamiento:
    workout = workouts_repository.get_workout_for_user(
        session, user.id_usuario, workout_id
    )
    if workout is None:
        raise ResourceNotFoundError
    return workout


def _utc_date(value: datetime) -> date:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).date()


def progress_summary(session: Session, user: Usuario) -> ProgressSummaryResponse:
    history = workouts_repository.list_workout_history(
        session, user.id_usuario, limit=500
    )
    workouts = [
        item
        for item in history
        if (item.estado or "").strip().lower() in {"completado", "completada"}
    ]
    workouts = sorted(workouts, key=lambda item: item.fecha)

    today = datetime.now(timezone.utc).date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today - timedelta(days=27)

    profile = profiles.get_profile_by_user(session, user.id_usuario)
    weekly_target = profile.frecuencia_semana if profile else None

    total_duration = sum(int(item.duracion_real or 0) for item in workouts)
    total_volume = 0.0
    weekly_volume = 0.0
    weekly_sessions = 0
    recent_sessions = 0
    rpe_values: list[float] = []
    load_points: list[dict[str, Any]] = []
    workout_loads: list[float] = []

    for workout in workouts:
        volume, _, average_load, average_rpe = _workout_metrics(workout)
        total_volume += volume
        workout_date = _utc_date(workout.fecha)
        if workout_date >= week_start:
            weekly_volume += volume
            weekly_sessions += 1
        if workout_date >= month_start:
            recent_sessions += 1
        if average_rpe is not None:
            rpe_values.append(average_rpe)
        if average_load is not None:
            workout_loads.append(average_load)
            load_points.append(
                {"fecha": workout_date, "carga_promedio": _round(average_load, 2)}
            )

    average_rpe = sum(rpe_values) / len(rpe_values) if rpe_values else None
    average_duration = total_duration / len(workouts) if workouts else None

    compliance = None
    consistency = None
    if weekly_target and weekly_target > 0:
        compliance = min(100.0, (weekly_sessions / weekly_target) * 100)
        consistency = min(100.0, (recent_sessions / (weekly_target * 4)) * 100)

    load_progress = None
    if len(workout_loads) >= 6:
        previous = workout_loads[-6:-3]
        recent = workout_loads[-3:]
        previous_average = sum(previous) / len(previous)
        recent_average = sum(recent) / len(recent)
        if previous_average > 0:
            load_progress = ((recent_average - previous_average) / previous_average) * 100

    return ProgressSummaryResponse(
        has_data=bool(workouts),
        sesiones_totales=len(workouts),
        sesiones_semana=weekly_sessions,
        objetivo_semanal=weekly_target,
        cumplimiento_semanal=_round(compliance, 1) if compliance is not None else None,
        consistencia_4_semanas=_round(consistency, 1) if consistency is not None else None,
        duracion_total=total_duration,
        duracion_promedio=_round(average_duration, 1) if average_duration is not None else None,
        volumen_total=_round(total_volume, 2),
        volumen_semanal=_round(weekly_volume, 2),
        rpe_promedio=_round(average_rpe, 1) if average_rpe is not None else None,
        progreso_cargas_pct=_round(load_progress, 1) if load_progress is not None else None,
        evolucion_cargas=load_points[-10:],
    )
