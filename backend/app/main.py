import json
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Deque, Dict, List
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .auth.routes import profile_router, router as auth_router
from .db.health import check_database
from .db.session import engine
from .personal.routes import router as personal_router
from .prompts import SYSTEM_PROMPT, ROUTINE_PROMPT, PROGRESS_PROMPT

logger = logging.getLogger("smartfitness.api")

# Carga backend/.env aunque uvicorn se inicie desde la raíz del proyecto.
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH)


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = (
    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    or "gemini-3.5-flash-lite"
)
GEMINI_FALLBACK_MODELS = tuple(
    dict.fromkeys(
        model.strip()
        for model in os.getenv(
            "GEMINI_FALLBACK_MODELS",
            "gemini-3-flash-preview,gemini-3.5-flash,gemini-3.1-flash-lite",
        ).split(",")
        if model.strip()
    )
)
GEMINI_MODEL_COOLDOWN_SECONDS = _int_env("GEMINI_MODEL_COOLDOWN_SECONDS", 300)
try:
    GEMINI_REQUEST_TIMEOUT_SECONDS = max(
        5.0, float(os.getenv("GEMINI_REQUEST_TIMEOUT_SECONDS", "20"))
    )
except ValueError:
    GEMINI_REQUEST_TIMEOUT_SECONDS = 20.0
GEMINI_MODELS = tuple(
    dict.fromkeys(model for model in (GEMINI_MODEL, *GEMINI_FALLBACK_MODELS) if model)
)
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").strip() or "http://localhost:5173"
AI_RATE_LIMIT_PER_MINUTE = _int_env("AI_RATE_LIMIT_PER_MINUTE", 30)

# Modelos que fallaron recientemente. Se evitan temporalmente para no repetir
# esperas largas cuando el proveedor está saturado o el modelo no responde.
_MODEL_COOLDOWN: Dict[str, float] = {}

ALLOWED_ORIGINS = list(
    dict.fromkeys([FRONTEND_ORIGIN, "http://localhost:5173", "http://127.0.0.1:5173"])
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Cierra el pool de PostgreSQL al apagar la aplicación."""
    yield
    engine.dispose()


app = FastAPI(title="Smart Fitness AI API", version="0.5.0", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(personal_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if not GEMINI_API_KEY:
    logger.warning(
        "GEMINI_API_KEY no configurada: los endpoints de IA responderán con el modo de respaldo."
    )

# Límite simple en memoria. Es suficiente para el prototipo local; en producción
# conviene un almacén compartido (Redis) si se ejecutan varios workers.
_RATE_LIMITS: Dict[str, Deque[float]] = defaultdict(deque)
_RATE_WINDOW_SECONDS = 60.0


def _rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _RATE_LIMITS[client_ip]
    while bucket and now - bucket[0] >= _RATE_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= AI_RATE_LIMIT_PER_MINUTE:
        raise HTTPException(
            status_code=429,
            detail="Demasiadas solicitudes de IA. Espera un momento e intenta de nuevo.",
        )
    bucket.append(now)


class CoachRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    profile: Dict[str, Any] = Field(default_factory=dict)
    routine: Dict[str, Any] = Field(default_factory=dict)
    progress: Dict[str, Any] = Field(default_factory=dict)
    recommendation: Dict[str, Any] = Field(default_factory=dict)


class GenericRequest(BaseModel):
    profile: Dict[str, Any] = Field(default_factory=dict)
    current_routine: Dict[str, Any] = Field(default_factory=dict)
    routine: Dict[str, Any] = Field(default_factory=dict)
    history: List[Any] = Field(default_factory=list)
    progress: Dict[str, Any] = Field(default_factory=dict)


def _required_text(value: Any, field: str, max_length: int = 120) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} debe ser un texto no vacío")
    return value.strip()[:max_length]


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} debe ser un entero positivo")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} debe ser un entero positivo") from exc
    if number <= 0 or float(value) != number:
        raise ValueError(f"{field} debe ser un entero positivo")
    return number


def _validate_routine_payload(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("La respuesta de rutina no es un objeto JSON")

    routine = data.get("routine")
    if not isinstance(routine, dict):
        raise ValueError("La respuesta no contiene el objeto routine")

    routine["nombre"] = _required_text(routine.get("nombre"), "routine.nombre", 120)
    routine["sesion_hoy"] = _required_text(routine.get("sesion_hoy"), "routine.sesion_hoy", 120)

    ejercicios = routine.get("ejercicios")
    if not isinstance(ejercicios, list) or not ejercicios:
        raise ValueError("routine.ejercicios debe ser una lista con al menos un ejercicio")
    if len(ejercicios) > 30:
        raise ValueError("routine.ejercicios excede el máximo permitido")

    for index, exercise in enumerate(ejercicios):
        if not isinstance(exercise, dict):
            raise ValueError(f"ejercicios[{index}] no es un objeto")
        exercise["nombre"] = _required_text(
            exercise.get("nombre"), f"ejercicios[{index}].nombre", 120
        )
        for field in ("orden", "series", "reps_objetivo"):
            exercise[field] = _positive_int(
                exercise.get(field), f"ejercicios[{index}].{field}"
            )

    return data


def _validate_progress_payload(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("La respuesta de progreso no es un objeto JSON")

    summary = data.get("summary")
    recommendation = data.get("recommendation")
    if not isinstance(summary, str) or not summary.strip():
        if isinstance(recommendation, str) and recommendation.strip():
            summary = recommendation
        else:
            raise ValueError("La respuesta de progreso no contiene un resumen válido")

    data["summary"] = summary.strip()[:2000]
    if "recommendation" in data and not isinstance(data["recommendation"], str):
        raise ValueError("recommendation debe ser texto")
    if "type" in data and not isinstance(data["type"], str):
        raise ValueError("type debe ser texto")
    if "confidence" in data:
        confidence = data["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ValueError("confidence debe ser numérico")
        if confidence < 0:
            raise ValueError("confidence no puede ser negativo")

    return data


def _models_to_try() -> List[str]:
    """Prioriza el modelo principal y pospone los que fallaron hace poco."""
    now = time.monotonic()
    available = [model for model in GEMINI_MODELS if _MODEL_COOLDOWN.get(model, 0) <= now]
    cooling = [model for model in GEMINI_MODELS if _MODEL_COOLDOWN.get(model, 0) > now]
    return available + cooling


def _is_retryable_ai_error(exc: Exception) -> bool:
    """Solo se prueba otro modelo ante errores de red, saturación o modelo inválido."""
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in {404, 408, 429, 500, 502, 503, 504}
    return False


async def gemini_call(user_prompt: str, json_mode: bool = False) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY no configurada")

    headers = {"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"}
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 2048,
        },
    }
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"

    last_error: Exception | None = None
    async with httpx.AsyncClient(timeout=GEMINI_REQUEST_TIMEOUT_SECONDS) as client:
        for model in _models_to_try():
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{quote(model, safe='')}:generateContent"
            )
            try:
                response = await client.post(url, headers=headers, json=body)
                response.raise_for_status()
                data = response.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                _MODEL_COOLDOWN.pop(model, None)
                if model != GEMINI_MODEL:
                    logger.info("Gemini respondió con el modelo de respaldo %s", model)
                return text
            except (KeyError, IndexError, TypeError) as exc:
                # No se devuelve la respuesta completa al cliente: puede contener detalles internos.
                raise RuntimeError("Respuesta inesperada de Gemini") from exc
            except Exception as exc:
                last_error = exc
                if not _is_retryable_ai_error(exc):
                    raise
                _MODEL_COOLDOWN[model] = time.monotonic() + GEMINI_MODEL_COOLDOWN_SECONDS
                logger.warning(
                    "Gemini falló con el modelo %s (%s); probando el siguiente modelo",
                    model,
                    type(exc).__name__,
                )

    if last_error is not None:
        raise last_error
    raise RuntimeError("No hay modelos de Gemini configurados")


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "ai_configured": bool(GEMINI_API_KEY),
        "model": GEMINI_MODEL,
        "fallback_models": list(GEMINI_FALLBACK_MODELS),
        "mode": "gemini" if GEMINI_API_KEY else "demo",
        "rate_limit_per_minute": AI_RATE_LIMIT_PER_MINUTE,
        "database": check_database(),
    }


@app.post("/api/ai/coach")
async def coach(req: CoachRequest, _: None = Depends(_rate_limit)):
    context = {
        "profile": req.profile,
        "routine": req.routine,
        "progress": req.progress,
        "active_recommendation": req.recommendation,
    }
    prompt = (
        "Responde en español, de forma breve, clara y útil para el usuario. "
        "No inventes información.\n\n"
        f"CONTEXTO:\n{json.dumps(context, ensure_ascii=False)}\n\n"
        f"CONSULTA DEL USUARIO:\n{req.message}"
    )
    try:
        answer = await gemini_call(prompt, json_mode=False)
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Respuesta vacía de Gemini")
        return {"answer": answer.strip(), "source": "gemini"}
    except Exception as exc:
        logger.warning("Coach: falló Gemini (%s)", type(exc).__name__)
        if isinstance(exc, httpx.TimeoutException):
            detail = "Gemini tardó demasiado en responder. Intenta otra vez en un momento."
        elif isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
            detail = (
                "Gemini rechazó la clave configurada. Revísala en backend/.env."
                if status in {401, 403}
                else "Gemini está limitando o no pudo procesar la solicitud. Intenta más tarde."
            )
        elif "no configurada" in str(exc).lower():
            detail = "Gemini no tiene clave configurada. Agrega GEMINI_API_KEY en backend/.env."
        else:
            detail = "El proveedor de IA no pudo responder. Revisa su configuración y vuelve a intentarlo."
        return {
            "answer": (
                "El servicio de IA no está disponible temporalmente. "
                "Tu rutina y registros permanecen sin cambios."
            ),
            "source": "fallback",
            "detail": detail,
        }


@app.post("/api/ai/routine")
async def generate_routine(req: GenericRequest, _: None = Depends(_rate_limit)):
    prompt = (
        f"{ROUTINE_PROMPT}\n\nPERFIL:\n{json.dumps(req.profile, ensure_ascii=False)}"
        f"\n\nRUTINA ACTUAL:\n{json.dumps(req.current_routine, ensure_ascii=False)}"
    )
    try:
        raw = await gemini_call(prompt, json_mode=True)
        data = json.loads(raw)
        validated = _validate_routine_payload(data)
        validated["source"] = "gemini"
        return validated
    except Exception as exc:
        logger.warning("Rutina en modo respaldo: %s", exc)
        return {
            "message": "No fue posible generar una nueva rutina. Se conserva la rutina actual.",
            "source": "fallback",
            "detail": "Servicio de IA no disponible. No se modificó la rutina.",
        }


@app.post("/api/ai/progress")
async def analyze_progress(req: GenericRequest, _: None = Depends(_rate_limit)):
    context = {
        "profile": req.profile,
        "routine": req.routine,
        "history": req.history,
        "progress": req.progress,
    }
    prompt = f"{PROGRESS_PROMPT}\n\nCONTEXTO:\n{json.dumps(context, ensure_ascii=False)}"
    try:
        raw = await gemini_call(prompt, json_mode=True)
        data = json.loads(raw)
        validated = _validate_progress_payload(data)
        validated["source"] = "gemini"
        return validated
    except Exception as exc:
        logger.warning("Progreso en modo respaldo: %s", exc)
        return {
            "summary": (
                "El entrenamiento e historial permanecen guardados, pero el análisis "
                "inteligente no está disponible temporalmente."
            ),
            "type": "fallback",
            "confidence": 0,
            "source": "fallback",
            "detail": "Servicio de IA no disponible. Se muestra un resumen de respaldo.",
        }
