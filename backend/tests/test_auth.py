from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main
from app.db.session import get_db
from app.models import SesionUsuario, Usuario

REGISTER_PAYLOAD = {
    "nombre": "Ana Pérez",
    "email": "ana.perez@example.com",
    "password": "ClaveSegura123!",
    "edad": 31,
    "estatura": 170,
    "peso_actual": 64.5,
    "nivel_condicion": "Intermedio",
    "objetivo_principal": "Hipertrofia y Fuerza",
    "frecuencia_semana": 4,
    "tiempo_sesion": 60,
    "equipamiento": "Gimnasio comercial completo",
    "preferencias_ia": {"carga": True, "descanso": True},
}


@pytest.fixture(autouse=True)
def clear_rate_limits():
    main._RATE_LIMITS.clear()
    yield
    main._RATE_LIMITS.clear()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.pop(get_db, None)


def register(client, **overrides):
    payload = {**REGISTER_PAYLOAD, **overrides}
    return client.post("/api/auth/register", json=payload)


def csrf(client) -> str:
    value = client.cookies.get("sf_csrf")
    assert value
    return value


def test_register_hashes_password_and_sets_secure_cookie_contract(client, db_session):
    response = register(client)

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "ana.perez@example.com"
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]

    stored = db_session.scalar(
        select(Usuario).where(Usuario.email == "ana.perez@example.com")
    )
    assert stored is not None
    assert stored.password_hash.startswith("$argon2id$")
    assert stored.password_hash != REGISTER_PAYLOAD["password"]

    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(item for item in cookies if item.startswith("sf_session="))
    csrf_cookie = next(item for item in cookies if item.startswith("sf_csrf="))
    assert "HttpOnly" in session_cookie
    assert "HttpOnly" not in csrf_cookie


def test_register_rejects_duplicate_email(client):
    assert register(client).status_code == 201

    duplicate = register(client, nombre="Otra persona")

    assert duplicate.status_code == 409
    assert "correo" in duplicate.json()["detail"].lower()


def test_login_correct_and_incorrect(client):
    assert register(client).status_code == 201
    client.cookies.clear()

    wrong = client.post(
        "/api/auth/login",
        json={"email": REGISTER_PAYLOAD["email"], "password": "incorrecta"},
    )
    assert wrong.status_code == 401

    correct = client.post(
        "/api/auth/login",
        json={
            "email": REGISTER_PAYLOAD["email"],
            "password": REGISTER_PAYLOAD["password"],
            "remember": True,
        },
    )
    assert correct.status_code == 200
    assert correct.json()["user"]["nombre"] == "Ana Pérez"

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "ana.perez@example.com"


def test_me_requires_a_valid_session(client):
    assert client.get("/api/auth/me").status_code == 401

    client.cookies.set("sf_session", "token-invalido")
    assert client.get("/api/auth/me").status_code == 401


def test_logout_revokes_session_and_clears_cookies(client):
    assert register(client).status_code == 201
    token = csrf(client)

    response = client.post("/api/auth/logout", headers={"X-CSRF-Token": token})

    assert response.status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert client.cookies.get("sf_session") is None


def test_logout_rejects_missing_csrf(client):
    assert register(client).status_code == 201

    response = client.post("/api/auth/logout")

    assert response.status_code == 403
    assert client.get("/api/auth/me").status_code == 200


def test_expired_session_is_rejected(client, db_session):
    assert register(client).status_code == 201
    stored_session = db_session.scalar(select(SesionUsuario))
    assert stored_session is not None

    stored_session.expira_en = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_two_users_are_isolated(client, db_session):
    assert register(client).status_code == 201

    other = TestClient(main.app)
    other_payload = {
        **REGISTER_PAYLOAD,
        "nombre": "Luis Torres",
        "email": "luis.torres@example.com",
    }
    assert other.post("/api/auth/register", json=other_payload).status_code == 201

    me_a = client.get("/api/auth/me").json()["user"]
    me_b = other.get("/api/auth/me").json()["user"]
    assert me_a["email"] == "ana.perez@example.com"
    assert me_b["email"] == "luis.torres@example.com"

    updated = client.put(
        "/api/profile",
        headers={"X-CSRF-Token": csrf(client)},
        json={"nombre": "Ana Actualizada", "peso_actual": 63.2},
    )
    assert updated.status_code == 200
    assert updated.json()["user"]["nombre"] == "Ana Actualizada"

    me_b_after = other.get("/api/auth/me").json()["user"]
    assert me_b_after["nombre"] == "Luis Torres"
    assert float(me_b_after["peso_actual"]) == 64.5

    other.close()


def test_profile_update_requires_csrf(client):
    assert register(client).status_code == 201

    response = client.put("/api/profile", json={"nombre": "Sin CSRF"})

    assert response.status_code == 403
    current = client.get("/api/auth/me").json()["user"]
    assert current["nombre"] == "Ana Pérez"
