import asyncio
import json
import time

import httpx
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


class _FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.request = httpx.Request("POST", "https://example.test")

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "error de prueba", request=self.request, response=self
            )

    def json(self):
        return self._payload


class _FakeAsyncClient:
    responses = []
    calls = []

    def __init__(self, *args, **kwargs):
        self.calls = []
        _FakeAsyncClient.calls.append(self.calls)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, json=None):
        self.calls.append(url)
        return _FakeAsyncClient.responses.pop(0)


def _use_models(monkeypatch, fallbacks=("respaldo",)):
    monkeypatch.setattr(main, "GEMINI_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(main, "GEMINI_MODEL", "principal")
    monkeypatch.setattr(main, "GEMINI_FALLBACK_MODELS", tuple(fallbacks))
    monkeypatch.setattr(main, "GEMINI_MODELS", ("principal", *fallbacks))
    main._MODEL_COOLDOWN.clear()


def test_gemini_uses_fallback_when_primary_model_is_saturated(monkeypatch):
    _use_models(monkeypatch)
    _FakeAsyncClient.responses = [
        _FakeResponse(503),
        _FakeResponse(
            200, {"candidates": [{"content": {"parts": [{"text": "respuesta ok"}]}}]}
        ),
    ]
    monkeypatch.setattr(main.httpx, "AsyncClient", _FakeAsyncClient)

    text = asyncio.run(main.gemini_call("hola"))

    assert text == "respuesta ok"
    calls = _FakeAsyncClient.calls[-1]
    assert "principal" in calls[0]
    assert "respaldo" in calls[1]
    assert main._MODEL_COOLDOWN["principal"] > time.monotonic()


def test_gemini_does_not_retry_on_invalid_request(monkeypatch):
    _use_models(monkeypatch)
    _FakeAsyncClient.responses = [_FakeResponse(400)]
    monkeypatch.setattr(main.httpx, "AsyncClient", _FakeAsyncClient)

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(main.gemini_call("hola"))

    assert len(_FakeAsyncClient.calls[-1]) == 1
