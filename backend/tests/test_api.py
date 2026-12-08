import json

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture(autouse=True)
def clear_rate_limits():
    main._RATE_LIMITS.clear()
    yield
    main._RATE_LIMITS.clear()


@pytest.fixture
def client():
    return TestClient(main.app)


def test_health_keeps_existing_contract_and_reports_mode(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert isinstance(body["ai_configured"], bool)
    assert isinstance(body["model"], str) and body["model"]
    assert body["mode"] in {"gemini", "demo"}


def test_health_reports_demo_without_key(client, monkeypatch):
    monkeypatch.setattr(main, "GEMINI_API_KEY", "")

    body = client.get("/api/health").json()

    assert body["ai_configured"] is False
    assert body["mode"] == "demo"


def test_coach_requires_a_message(client):
    response = client.post("/api/ai/coach", json={})

    assert response.status_code == 422


def test_coach_rejects_oversized_message(client):
    response = client.post("/api/ai/coach", json={"message": "x" * 4001})

    assert response.status_code == 422


def test_coach_fallback_does_not_expose_internal_error(client, monkeypatch):
    async def failing_call(*args, **kwargs):
        raise RuntimeError("detalle-interno-que-no-debe-salir")

    monkeypatch.setattr(main, "gemini_call", failing_call)
    monkeypatch.setattr(main, "AI_RATE_LIMIT_PER_MINUTE", 100)

    response = client.post("/api/ai/coach", json={"message": "¿Qué entreno hoy?"})

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "fallback"
    assert "detalle-interno-que-no-debe-salir" not in response.text


def test_routine_accepts_valid_ai_payload(client, monkeypatch):
    payload = {
        "routine": {
            "nombre": "Rutina de prueba",
            "sesion_hoy": "Torso",
            "ejercicios": [
                {
                    "nombre": "Press de banca",
                    "orden": 1,
                    "series": 4,
                    "reps_objetivo": 8,
                }
            ],
        }
    }

    async def valid_call(*args, **kwargs):
        return json.dumps(payload)

    monkeypatch.setattr(main, "gemini_call", valid_call)
    monkeypatch.setattr(main, "AI_RATE_LIMIT_PER_MINUTE", 100)

    response = client.post("/api/ai/routine", json={"profile": {}})

    assert response.status_code == 200
    assert response.json()["routine"]["nombre"] == "Rutina de prueba"


def test_routine_rejects_empty_exercise_list(client, monkeypatch):
    async def empty_routine(*args, **kwargs):
        return json.dumps(
            {
                "routine": {
                    "nombre": "Rutina vacía",
                    "sesion_hoy": "Torso",
                    "ejercicios": [],
                }
            }
        )

    monkeypatch.setattr(main, "gemini_call", empty_routine)
    monkeypatch.setattr(main, "AI_RATE_LIMIT_PER_MINUTE", 100)

    response = client.post("/api/ai/routine", json={"profile": {}})
    body = response.json()

    assert response.status_code == 200
    assert body["source"] == "fallback"
    assert "routine" not in body


def test_progress_accepts_valid_payload_and_marks_source(client, monkeypatch):
    async def valid_progress(*args, **kwargs):
        return json.dumps(
            {
                "summary": "Progreso estable.",
                "recommendation": "Mantén la carga.",
                "confidence": 0.8,
                "type": "mantener",
            }
        )

    monkeypatch.setattr(main, "gemini_call", valid_progress)
    monkeypatch.setattr(main, "AI_RATE_LIMIT_PER_MINUTE", 100)

    response = client.post("/api/ai/progress", json={"history": []})
    body = response.json()

    assert response.status_code == 200
    assert body["source"] == "gemini"
    assert body["summary"] == "Progreso estable."


def test_progress_rejects_malformed_payload(client, monkeypatch):
    async def malformed_progress(*args, **kwargs):
        return json.dumps({"confidence": 0.5})

    monkeypatch.setattr(main, "gemini_call", malformed_progress)
    monkeypatch.setattr(main, "AI_RATE_LIMIT_PER_MINUTE", 100)

    response = client.post("/api/ai/progress", json={"history": []})
    body = response.json()

    assert response.status_code == 200
    assert body["source"] == "fallback"


def test_ai_rate_limit_returns_429(client, monkeypatch):
    async def healthy_call(*args, **kwargs):
        return "Respuesta de prueba"

    monkeypatch.setattr(main, "gemini_call", healthy_call)
    monkeypatch.setattr(main, "AI_RATE_LIMIT_PER_MINUTE", 2)

    first = client.post("/api/ai/coach", json={"message": "uno"})
    second = client.post("/api/ai/coach", json={"message": "dos"})
    third = client.post("/api/ai/coach", json={"message": "tres"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
