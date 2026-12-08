import json
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import (
    DetalleEntrenamiento,
    Ejercicio,
    Entrenamiento,
    PerfilFitness,
    Rutina,
    SerieEntrenamiento,
    Usuario,
)
from app.repositories import exercises, objectives, profiles, routines, users, workouts

TEST_HASH = "$2b$12$abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMN"


def make_user(session, email: str, nombre: str = "Atleta Demo") -> Usuario:
    return users.create_user(
        session, nombre=nombre, email=email, password_hash=TEST_HASH
    )


def make_exercise(session, nombre: str = "Press de banca") -> Ejercicio:
    return exercises.create_exercise(
        session,
        nombre=nombre,
        grupo_muscular="Pecho",
        nivel="Intermedio",
        tipo_equipo="Barra",
    )


def make_profile(session, user: Usuario) -> PerfilFitness:
    return profiles.create_profile(
        session,
        user_id=user.id_usuario,
        edad=28,
        estatura=Decimal("168.00"),
        peso_actual=Decimal("62.40"),
        nivel_condicion="Intermedio",
        objetivo_principal="Hipertrofia y Fuerza",
        frecuencia_semana=4,
        tiempo_sesion=60,
        equipamiento="Gimnasio comercial completo",
        preferencias_ia={"carga": True, "descanso": True},
    )


def make_routine(session, user: Usuario, exercise: Ejercicio) -> Rutina:
    return routines.create_routine(
        session,
        user_id=user.id_usuario,
        nombre="Torso & Empuje",
        estado="Activa",
        version=1,
        fecha_inicio=date(2026, 11, 11),
        ejercicios=[
            {
                "id_ejercicio": exercise.id_ejercicio,
                "dia_semana": 1,
                "orden": 1,
                "series": 4,
                "reps_objetivo": 8,
                "carga_objetivo": 50,
                "rir_objetivo": 2,
                "descanso": 90,
            }
        ],
    )


def make_workout(session, user: Usuario, exercise: Ejercicio) -> Entrenamiento:
    return workouts.create_workout(
        session,
        user_id=user.id_usuario,
        duracion_real=58,
        estado="Completado",
        fecha=datetime(2026, 11, 11, 9, 0, tzinfo=timezone.utc),
        ejercicios=[
            {
                "id_ejercicio": exercise.id_ejercicio,
                "series_real": 2,
                "reps_real": 8,
                "carga_real": 50,
                "rpe": 8,
                "descanso_real": 90,
                "series": [
                    {
                        "numero_serie": 1,
                        "reps": 8,
                        "carga": 50,
                        "rpe": 8,
                        "descanso": 90,
                    },
                    {
                        "numero_serie": 2,
                        "reps": 7,
                        "carga": 50,
                        "rpe": 9,
                        "descanso": 120,
                    },
                ],
            }
        ],
    )


def test_database_connection_is_postgresql(db_session):
    assert db_session.bind.dialect.name == "postgresql"
    assert db_session.execute(text("SELECT 1")).scalar() == 1


def test_migrations_created_expected_tables(db_session):
    tables = set(
        db_session.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).scalars()
    )
    assert {
        "usuario",
        "perfil_fitness",
        "objetivo_personal",
        "rutina",
        "ejercicio",
        "detalle_rutina",
        "entrenamiento",
        "detalle_entrenamiento",
        "serie_entrenamiento",
    }.issubset(tables)


def test_create_and_recover_profile(db_session, session_factory):
    user = make_user(db_session, "perfil@example.com")
    make_profile(db_session, user)
    db_session.commit()

    with session_factory() as new_session:
        recovered = profiles.get_profile_by_user(new_session, user.id_usuario)

    assert recovered is not None
    assert recovered.nivel_condicion == "Intermedio"
    assert recovered.edad == 28
    assert Decimal(recovered.peso_actual) == Decimal("62.40")
    assert json.loads(recovered.preferencias_ia)["carga"] is True


def test_update_profile_is_persisted(db_session, session_factory):
    user = make_user(db_session, "update@example.com")
    profile = make_profile(db_session, user)
    db_session.commit()

    profiles.update_profile(db_session, profile, peso_actual=Decimal("61.80"))
    db_session.commit()

    with session_factory() as new_session:
        recovered = profiles.get_profile_by_user(new_session, user.id_usuario)

    assert Decimal(recovered.peso_actual) == Decimal("61.80")


def test_create_routine_and_load_associated_exercises(db_session, session_factory):
    user = make_user(db_session, "rutina@example.com")
    exercise = make_exercise(db_session, "Press de banca")
    make_routine(db_session, user, exercise)
    db_session.commit()

    with session_factory() as new_session:
        loaded = routines.list_routines_for_user(new_session, user.id_usuario)

    assert len(loaded) == 1
    assert loaded[0].nombre == "Torso & Empuje"
    assert len(loaded[0].detalles) == 1
    assert loaded[0].detalles[0].ejercicio.nombre == "Press de banca"
    assert loaded[0].detalles[0].series == 4


def test_create_workout_with_sets_and_recover_history_in_new_session(
    db_session, session_factory
):
    user = make_user(db_session, "historial@example.com")
    exercise = make_exercise(db_session, "Sentadilla")
    make_workout(db_session, user, exercise)
    db_session.commit()

    with session_factory() as new_session:
        history = workouts.list_workout_history(new_session, user.id_usuario)
        total = workouts.count_workout_history(new_session, user.id_usuario)

    assert total == 1
    assert history[0].duracion_real == 58
    assert len(history[0].detalles) == 1
    assert history[0].detalles[0].ejercicio.nombre == "Sentadilla"
    assert [serie.numero_serie for serie in history[0].detalles[0].series] == [1, 2]
    assert history[0].detalles[0].series[1].reps == 7


def test_history_and_routines_are_scoped_by_user(db_session, session_factory):
    user_a = make_user(db_session, "a@example.com", "Usuaria A")
    user_b = make_user(db_session, "b@example.com", "Usuaria B")
    exercise = make_exercise(db_session, "Remo")
    make_routine(db_session, user_a, exercise)
    make_workout(db_session, user_a, exercise)
    db_session.commit()

    with session_factory() as new_session:
        assert len(routines.list_routines_for_user(new_session, user_a.id_usuario)) == 1
        assert routines.list_routines_for_user(new_session, user_b.id_usuario) == []
        assert len(workouts.list_workout_history(new_session, user_a.id_usuario)) == 1
        assert workouts.list_workout_history(new_session, user_b.id_usuario) == []
        assert (
            workouts.get_workout_for_user(
                new_session, user_b.id_usuario, 1
            )
            is None
        )


def test_foreign_key_integrity_rejects_unknown_exercise(db_session):
    user = make_user(db_session, "fk@example.com")

    with pytest.raises(IntegrityError):
        routines.create_routine(
            db_session,
            user_id=user.id_usuario,
            nombre="Rutina inválida",
            estado="Activa",
            ejercicios=[
                {
                    "id_ejercicio": 999999,
                    "dia_semana": 1,
                    "orden": 1,
                    "series": 3,
                    "reps_objetivo": 10,
                }
            ],
        )
    db_session.rollback()


def test_transaction_rollback_does_not_leave_partial_data(db_session):
    make_user(db_session, "rollback@example.com")
    db_session.flush()

    with pytest.raises(IntegrityError):
        make_user(db_session, "rollback@example.com")
    db_session.rollback()

    count = db_session.scalar(select(func.count(Usuario.id_usuario)))
    assert count == 0


def test_objectives_crud_and_user_scope(db_session, session_factory):
    user_a = make_user(db_session, "objetivo-a@example.com")
    user_b = make_user(db_session, "objetivo-b@example.com")
    objective = objectives.create_objective(
        db_session,
        user_id=user_a.id_usuario,
        tipo="peso",
        descripcion="Reducir grasa manteniendo fuerza",
        valor_objetivo=58,
        unidad="kg",
        fecha_objetivo=date(2027, 3, 1),
    )
    db_session.commit()

    with session_factory() as new_session:
        assert len(objectives.list_objectives(new_session, user_a.id_usuario)) == 1
        assert objectives.list_objectives(new_session, user_b.id_usuario) == []
        assert (
            objectives.get_objective(
                new_session, user_b.id_usuario, objective.id_objetivo
            )
            is None
        )

    objectives.update_objective(db_session, objective, estado="completado")
    db_session.commit()

    with session_factory() as new_session:
        recovered = objectives.get_objective(
            new_session, user_a.id_usuario, objective.id_objetivo
        )
        assert recovered.estado == "completado"

    objectives.delete_objective(db_session, objective)
    db_session.commit()

    with session_factory() as new_session:
        assert objectives.list_objectives(new_session, user_a.id_usuario) == []


def test_delete_workout_cascades_to_sets(db_session, session_factory):
    user = make_user(db_session, "cascade@example.com")
    exercise = make_exercise(db_session, "Peso muerto")
    workout = make_workout(db_session, user, exercise)
    db_session.commit()

    workouts.delete_workout(db_session, workout)
    db_session.commit()

    with session_factory() as new_session:
        series_count = new_session.scalar(
            select(func.count(SerieEntrenamiento.id_serie))
        )
        detail_count = new_session.scalar(
            select(func.count(DetalleEntrenamiento.id_detalle_entrenamiento))
        )

    assert series_count == 0
    assert detail_count == 0


def test_user_delete_cascades_owned_data(db_session, session_factory):
    user = make_user(db_session, "delete-user@example.com")
    exercise = make_exercise(db_session, "Dominadas")
    make_profile(db_session, user)
    make_routine(db_session, user, exercise)
    make_workout(db_session, user, exercise)
    db_session.commit()

    users.delete_user(db_session, user)
    db_session.commit()

    with session_factory() as new_session:
        assert new_session.get(Usuario, user.id_usuario) is None
        assert new_session.scalar(select(func.count(PerfilFitness.id_perfil))) == 0
        assert new_session.scalar(select(func.count(Rutina.id_rutina))) == 0
        assert new_session.scalar(select(func.count(Entrenamiento.id_entrenamiento))) == 0
