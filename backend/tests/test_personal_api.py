"""Pruebas de endpoints personales: rutinas, entrenamientos y progreso."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import main
from app.db.session import get_db
from app.models import Ejercicio, Entrenamiento, Rutina, SesionUsuario, Usuario

PASSWORD = "ClaveSegura123!"


@pytest.fixture
def client_factory(db_session):
    def override_get_db():
        yield db_session

    main.app.dependency_overrides[get_db] = override_get_db
    clients = []

    def make_client() -> TestClient:
        client = TestClient(main.app)
        clients.append(client)
        return client

    yield make_client
    for client in clients:
        client.close()
    main.app.dependency_overrides.pop(get_db, None)


def register(client, email="atleta@example.com", nombre="Atleta Real"):
    response = client.post(
        "/api/auth/register",
        json={"nombre": nombre, "email": email, "password": PASSWORD},
    )
    assert response.status_code == 201, response.text
    return response.json()["user"]


def login(client, email="atleta@example.com"):
    response = client.post(
        "/api/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return response.json()["user"]


def csrf(client) -> str:
    value = client.cookies.get("sf_csrf")
    assert value
    return value


def create_routine(client, nombre="Fuerza Base", exercises=None):
    payload = {
        "nombre": nombre,
        "sesion_hoy": "Torso & Empuje",
        "objetivo": "Hipertrofia y Fuerza",
        "semana_actual": 1,
        "semanas_total": 8,
        "ejercicios": exercises
        or [
            {
                "nombre": "Press de banca",
                "grupo_muscular": "Pecho",
                "nivel": "Intermedio",
                "orden": 1,
                "series": 4,
                "reps_objetivo": 8,
                "carga_objetivo": 50,
                "unidad": "kg",
                "rir_objetivo": 2,
                "descanso": 90,
            },
            {
                "nombre": "Remo con barra",
                "grupo_muscular": "Espalda",
                "nivel": "Intermedio",
                "orden": 2,
                "series": 3,
                "reps_objetivo": 10,
                "carga_objetivo": 40,
                "unidad": "kg",
                "rir_objetivo": 2,
                "descanso": 75,
            },
        ],
    }
    response = client.post(
        "/api/routines", json=payload, headers={"X-CSRF-Token": csrf(client)}
    )
    assert response.status_code == 201, response.text
    return response.json()


def workout_payload(exercise_id: int, routine_id: int, request_id: str):
    return {
        "id_rutina": routine_id,
        "client_request_id": request_id,
        "duracion_real": 45,
        "estado": "Completado",
        "ejercicios": [
            {
                "id_ejercicio": exercise_id,
                "series_real": 2,
                "reps_real": 8,
                "carga_real": 50,
                "rpe": 8.5,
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
    }


def create_workout(client, exercise_id, routine_id, request_id="req-00000001"):
    response = client.post(
        "/api/workouts",
        json=workout_payload(exercise_id, routine_id, request_id),
        headers={"X-CSRF-Token": csrf(client)},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_routine_and_recover_it_in_a_new_session(client_factory, db_session):
    first = client_factory()
    register(first)
    routine = create_routine(first)
    assert routine["version"] == 1
    assert len(routine["ejercicios"]) == 2
    assert all(isinstance(item["id_ejercicio"], int) for item in routine["ejercicios"])

    first.close()
    second = client_factory()
    login(second)

    recovered = second.get("/api/routines")
    assert recovered.status_code == 200
    assert len(recovered.json()) == 1
    assert recovered.json()[0]["nombre"] == "Fuerza Base"
    assert recovered.json()[0]["ejercicios"][0]["nombre"] == "Press de banca"

    assert db_session.scalar(select(func.count(Rutina.id_rutina))) == 1


def test_new_routine_version_archives_previous_and_reuses_catalog(
    client_factory, db_session
):
    client = client_factory()
    register(client)
    first = create_routine(client)
    second = create_routine(client, nombre="Fuerza Base v2")

    assert first["version"] == 1
    assert second["version"] == 2

    items = client.get("/api/routines").json()
    assert [item["version"] for item in items] == [2, 1]
    assert items[0]["estado"] == "Activa"
    assert items[1]["estado"] == "Archivada"

    # Dos versiones, pero el catálogo no duplica los ejercicios por nombre.
    assert db_session.scalar(select(func.count(Ejercicio.id_ejercicio))) == 2


def test_workout_with_individual_sets_is_recovered_from_another_session(
    client_factory, db_session
):
    first = client_factory()
    register(first)
    routine = create_routine(first)
    exercise_id = routine["ejercicios"][0]["id_ejercicio"]
    workout = create_workout(first, exercise_id, routine["id_rutina"])

    assert workout["ejercicios_count"] == 1
    assert [item["numero_serie"] for item in workout["ejercicios"][0]["series"]] == [1, 2]
    assert workout["ejercicios"][0]["series"][1]["reps"] == 7

    first.close()
    second = client_factory()
    login(second)

    history = second.get("/api/workouts")
    assert history.status_code == 200
    assert len(history.json()) == 1
    workout_id = history.json()[0]["id_entrenamiento"]

    detail = second.get(f"/api/workouts/{workout_id}")
    assert detail.status_code == 200
    assert detail.json()["id_rutina"] == routine["id_rutina"]
    assert detail.json()["ejercicios"][0]["series"][1]["carga"] == 50


def test_progress_summary_uses_only_real_completed_workouts(client_factory):
    client = client_factory()
    register(client)
    routine = create_routine(client)
    exercise_id = routine["ejercicios"][0]["id_ejercicio"]
    create_workout(client, exercise_id, routine["id_rutina"], "req-summary-01")

    summary = client.get("/api/progress/summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["has_data"] is True
    assert body["sesiones_totales"] == 1
    assert body["duracion_total"] == 45
    # (8×50) + (7×50) = 750 kg de volumen.
    assert body["volumen_total"] == 750
    assert body["rpe_promedio"] == 8.5
    assert body["sesiones_semana"] == 1
    assert body["objetivo_semanal"] is None  # el registro de prueba no creó perfil
    assert body["cumplimiento_semanal"] is None
    assert len(body["evolucion_cargas"]) == 1


def test_progress_without_workouts_returns_empty_state(client_factory):
    client = client_factory()
    register(client)

    body = client.get("/api/progress/summary").json()

    assert body["has_data"] is False
    assert body["sesiones_totales"] == 0
    assert body["volumen_total"] == 0
    assert body["rpe_promedio"] is None
    assert body["cumplimiento_semanal"] is None


def test_user_cannot_read_or_modify_another_users_records(client_factory):
    client_a = client_factory()
    register(client_a, "a@example.com", "Usuaria A")
    routine_a = create_routine(client_a)
    workout_a = create_workout(
        client_a,
        routine_a["ejercicios"][0]["id_ejercicio"],
        routine_a["id_rutina"],
        "req-owner-a-01",
    )

    client_b = client_factory()
    register(client_b, "b@example.com", "Usuaria B")

    assert client_b.get("/api/routines").json() == []
    assert client_b.get("/api/workouts").json() == []
    assert client_b.get(f"/api/routines/{routine_a['id_rutina']}").status_code == 404
    assert (
        client_b.get(
            f"/api/workouts/{workout_a['id_entrenamiento']}"
        ).status_code
        == 404
    )

    update = client_b.put(
        f"/api/routines/{routine_a['id_rutina']}",
        json={"nombre": "Rutina ajena"},
        headers={"X-CSRF-Token": csrf(client_b)},
    )
    assert update.status_code == 404

    foreign_workout = client_b.post(
        "/api/workouts",
        json=workout_payload(
            routine_a["ejercicios"][0]["id_ejercicio"],
            routine_a["id_rutina"],
            "req-foreign-01",
        ),
        headers={"X-CSRF-Token": csrf(client_b)},
    )
    assert foreign_workout.status_code == 422

    # El intento ajeno no modificó la rutina original.
    assert client_a.get(f"/api/routines/{routine_a['id_rutina']}").json()[
        "nombre"
    ] == "Fuerza Base"


def test_invalid_payloads_are_rejected_without_writing(client_factory, db_session):
    client = client_factory()
    register(client)

    temporary_id = client.post(
        "/api/routines",
        json={
            "nombre": "Rutina IA",
            "ejercicios": [
                {
                    "id_ejercicio": "ia-123456",
                    "nombre": "Ejercicio inventado",
                    "orden": 1,
                    "series": 3,
                    "reps_objetivo": 10,
                }
            ],
        },
        headers={"X-CSRF-Token": csrf(client)},
    )
    assert temporary_id.status_code == 422

    invalid_workout = client.post(
        "/api/workouts",
        json={
            "duracion_real": 30,
            "ejercicios": [
                {
                    "id_ejercicio": 999999,
                    "series_real": 1,
                    "reps_real": 10,
                    "carga_real": 20,
                }
            ],
        },
        headers={"X-CSRF-Token": csrf(client)},
    )
    assert invalid_workout.status_code == 422

    negative = client.post(
        "/api/routines",
        json={
            "nombre": "Inválida",
            "ejercicios": [
                {
                    "nombre": "Press",
                    "orden": 1,
                    "series": 0,
                    "reps_objetivo": 10,
                }
            ],
        },
        headers={"X-CSRF-Token": csrf(client)},
    )
    assert negative.status_code == 422

    assert db_session.scalar(select(func.count(Rutina.id_rutina))) == 0
    assert db_session.scalar(select(func.count(Entrenamiento.id_entrenamiento))) == 0


def test_workout_is_idempotent_by_client_request_id(client_factory, db_session):
    client = client_factory()
    register(client)
    routine = create_routine(client)
    exercise_id = routine["ejercicios"][0]["id_ejercicio"]

    first = create_workout(client, exercise_id, routine["id_rutina"], "req-retry-01")
    retry = client.post(
        "/api/workouts",
        json=workout_payload(exercise_id, routine["id_rutina"], "req-retry-01"),
        headers={"X-CSRF-Token": csrf(client)},
    )

    assert retry.status_code == 200
    assert retry.json()["id_entrenamiento"] == first["id_entrenamiento"]
    assert db_session.scalar(select(func.count(Entrenamiento.id_entrenamiento))) == 1


def test_expired_session_cannot_access_personal_data(client_factory, db_session):
    client = client_factory()
    register(client)
    create_routine(client)

    auth_session = db_session.scalar(select(SesionUsuario))
    auth_session.expira_en = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    assert client.get("/api/routines").status_code == 401
    assert client.get("/api/workouts").status_code == 401
    assert client.get("/api/progress/summary").status_code == 401


def test_unauthenticated_requests_do_not_write(client_factory, db_session):
    client = client_factory()

    assert client.get("/api/routines").status_code == 401
    assert client.get("/api/exercises").status_code == 401
    assert (
        client.post("/api/routines", json={"nombre": "X", "ejercicios": []}).status_code
        == 401
    )
    assert db_session.scalar(select(func.count(Rutina.id_rutina))) == 0


def test_csrf_is_required_for_writes(client_factory):
    client = client_factory()
    register(client)

    response = client.post(
        "/api/routines",
        json={
            "nombre": "Sin CSRF",
            "ejercicios": [
                {
                    "nombre": "Press",
                    "orden": 1,
                    "series": 3,
                    "reps_objetivo": 10,
                }
            ],
        },
    )
    assert response.status_code == 403


def test_routine_update_replaces_details_and_keeps_owner(client_factory):
    client = client_factory()
    register(client)
    routine = create_routine(client)

    updated = client.put(
        f"/api/routines/{routine['id_rutina']}",
        headers={"X-CSRF-Token": csrf(client)},
        json={
            "nombre": "Fuerza Base Editada",
            "ejercicios": [
                {
                    "nombre": "Sentadilla",
                    "grupo_muscular": "Piernas",
                    "orden": 1,
                    "series": 5,
                    "reps_objetivo": 5,
                    "carga_objetivo": 80,
                    "unidad": "kg",
                }
            ],
        },
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["nombre"] == "Fuerza Base Editada"
    assert len(body["ejercicios"]) == 1
    assert body["ejercicios"][0]["nombre"] == "Sentadilla"
    assert body["ejercicios"][0]["series"] == 5
    assert body["version"] == routine["version"]
