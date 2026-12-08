"""Rutas autenticadas de rutinas, catálogo, entrenamientos y progreso."""
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_csrf
from app.db.session import get_db
from app.models import Usuario
from app.personal import service
from app.personal.schemas import (
    ExerciseResponse,
    ProgressSummaryResponse,
    RoutineCreate,
    RoutineResponse,
    RoutineUpdate,
    WorkoutCreate,
    WorkoutResponse,
)
from app.repositories import exercises as exercises_repository
from app.repositories import workouts as workouts_repository

router = APIRouter(prefix="/api", tags=["personal"])


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="El recurso no existe o no pertenece a tu cuenta.",
    )


@router.get("/exercises", response_model=list[ExerciseResponse])
def list_exercises(
    _user: Annotated[Usuario, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    grupo_muscular: Optional[str] = Query(default=None, max_length=80),
):
    exercises = exercises_repository.list_exercises(db, grupo_muscular)
    return [
        {
            "id_ejercicio": item.id_ejercicio,
            "nombre": item.nombre,
            "grupo_muscular": item.grupo_muscular,
            "nivel": item.nivel,
            "tipo_equipo": item.tipo_equipo,
        }
        for item in exercises
    ]


@router.get("/routines", response_model=list[RoutineResponse])
def list_routines(
    user: Annotated[Usuario, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return [service.routine_to_dict(item) for item in service.list_routines(db, user)]


@router.post(
    "/routines", response_model=RoutineResponse, status_code=status.HTTP_201_CREATED
)
def create_routine(
    payload: RoutineCreate,
    response: Response,
    user: Annotated[Usuario, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        routine = service.create_routine(db, user, payload)
        db.commit()
        db.refresh(routine)
    except service.InvalidPersonalDataError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se pudo guardar la rutina por un conflicto de datos.",
        ) from exc

    response.headers["Cache-Control"] = "no-store"
    return service.routine_to_dict(routine)


@router.get("/routines/{routine_id}", response_model=RoutineResponse)
def get_routine(
    routine_id: int,
    user: Annotated[Usuario, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        routine = service.get_routine(db, user, routine_id)
    except service.ResourceNotFoundError as exc:
        raise _not_found() from exc
    return service.routine_to_dict(routine)


@router.put("/routines/{routine_id}", response_model=RoutineResponse)
def update_routine(
    routine_id: int,
    payload: RoutineUpdate,
    user: Annotated[Usuario, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        routine = service.update_routine(db, user, routine_id, payload)
        db.commit()
        routine = service.get_routine(db, user, routine_id)
    except service.ResourceNotFoundError as exc:
        db.rollback()
        raise _not_found() from exc
    except service.InvalidPersonalDataError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se pudo actualizar la rutina por un conflicto de datos.",
        ) from exc

    return service.routine_to_dict(routine)


@router.get("/workouts", response_model=list[WorkoutResponse])
def list_workouts(
    user: Annotated[Usuario, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    items = service.list_workouts(db, user, limit=limit, offset=offset)
    return [service.workout_to_dict(item) for item in items]


@router.post("/workouts", response_model=WorkoutResponse)
def create_workout(
    payload: WorkoutCreate,
    response: Response,
    user: Annotated[Usuario, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        workout, duplicated = service.create_workout(db, user, payload)
        if not duplicated:
            db.commit()
            db.refresh(workout)
    except service.InvalidPersonalDataError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        existing = (
            workouts_repository.get_workout_by_request_id(
                db, user.id_usuario, payload.client_request_id
            )
            if payload.client_request_id
            else None
        )
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No se pudo registrar el entrenamiento por un conflicto de datos.",
            ) from exc
        workout, duplicated = existing, True

    response.status_code = (
        status.HTTP_200_OK if duplicated else status.HTTP_201_CREATED
    )
    response.headers["Cache-Control"] = "no-store"
    return service.workout_to_dict(workout)


@router.get("/workouts/{workout_id}", response_model=WorkoutResponse)
def get_workout(
    workout_id: int,
    user: Annotated[Usuario, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        workout = service.get_workout(db, user, workout_id)
    except service.ResourceNotFoundError as exc:
        raise _not_found() from exc
    return service.workout_to_dict(workout)


@router.get("/progress/summary", response_model=ProgressSummaryResponse)
def get_progress_summary(
    user: Annotated[Usuario, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return service.progress_summary(db, user)
