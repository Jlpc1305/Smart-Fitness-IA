"""Contrato de vectorizacion y normalizacion de pose compartido con el frontend.

Este modulo replica, en Python puro, el comportamiento de:

- ``frontend/src/services/poseMath.js``  (orden de landmarks)
- ``frontend/src/services/poseVector.js`` (vector de 99 valores y normalizacion)

No importa numpy, torch ni mediapipe: es la referencia ejecutable del contrato y
puede probarse con la biblioteca estandar. Cualquier cambio aqui debe reflejarse
en el JavaScript y viceversa; las pruebas de paridad comparan ambos resultados.

Decisiones que NO se pueden cambiar sin romper la compatibilidad:

- El vector tiene 33 landmarks x (x, y, z) = 99 valores en el orden exacto de
  ``LANDMARK_NAMES``.
- Se usan los landmarks normalizados de imagen de MediaPipe, nunca
  ``worldLandmarks``.
- El centro es el punto medio de las caderas (indices 23 y 24).
- La escala es la distancia hombro-cadera en 2D (X/Y). El eje Z se centra pero
  no participa en la escala.
- Respaldo: anchura de cadera si el torso degenera. Si tampoco hay anchura, la
  escala es 0 y el vector se devuelve centrado con ``normalized=False``; nunca
  se divide por cero ni se rellenan huecos.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

POSE_LANDMARK_COUNT = 33
POSE_VECTOR_LENGTH = POSE_LANDMARK_COUNT * 3
PREPROCESSING_VERSION = "pose-vector-3a.1"

# Orden oficial de MediaPipe Pose (BlazePose). No reordenar: la vectorizacion de
# 99 valores depende de este indice. Debe coincidir con poseMath.js.
LANDMARK_NAMES: Tuple[str, ...] = (
    "nose",
    "left_eye_inner",
    "left_eye",
    "left_eye_outer",
    "right_eye_inner",
    "right_eye",
    "right_eye_outer",
    "left_ear",
    "right_ear",
    "mouth_left",
    "mouth_right",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_pinky",
    "right_pinky",
    "left_index",
    "right_index",
    "left_thumb",
    "right_thumb",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
    "left_heel",
    "right_heel",
    "left_foot_index",
    "right_foot_index",
)

LANDMARK: Dict[str, int] = {
    "NOSE": 0,
    "LEFT_SHOULDER": 11,
    "RIGHT_SHOULDER": 12,
    "LEFT_ELBOW": 13,
    "RIGHT_ELBOW": 14,
    "LEFT_WRIST": 15,
    "RIGHT_WRIST": 16,
    "LEFT_HIP": 23,
    "RIGHT_HIP": 24,
    "LEFT_KNEE": 25,
    "RIGHT_KNEE": 26,
    "LEFT_ANKLE": 27,
    "RIGHT_ANKLE": 28,
    "LEFT_HEEL": 29,
    "RIGHT_HEEL": 30,
    "LEFT_FOOT_INDEX": 31,
    "RIGHT_FOOT_INDEX": 32,
}

# Articulaciones que el pipeline de la app considera clave para que una pose sea
# fiable. Se reutiliza como politica de filtrado en el preprocesamiento.
KEY_LANDMARKS: Tuple[int, ...] = (11, 12, 23, 24, 25, 26, 27, 28)

DEFAULT_NORMALIZATION: Dict[str, Any] = {
    "center_indices": (LANDMARK["LEFT_HIP"], LANDMARK["RIGHT_HIP"]),
    "shoulder_indices": (LANDMARK["LEFT_SHOULDER"], LANDMARK["RIGHT_SHOULDER"]),
    "hip_indices": (LANDMARK["LEFT_HIP"], LANDMARK["RIGHT_HIP"]),
    "use_z_for_scale": False,
    "epsilon": 1e-6,
}


class PoseVectorError(ValueError):
    """Error del contrato de pose con un codigo estable para pruebas."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {"valid": self.valid, "errors": list(self.errors)}


@dataclass(frozen=True)
class NormalizationResult:
    vector: Tuple[float, ...]
    normalized: bool
    scale: float
    center: Tuple[float, float, float]
    scale_source: str
    epsilon: float
    preprocessing_version: str = PREPROCESSING_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "vector": list(self.vector),
            "normalized": self.normalized,
            "scale": self.scale,
            "center": list(self.center),
            "scaleSource": self.scale_source,
            "epsilon": self.epsilon,
            "preprocessingVersion": self.preprocessing_version,
        }


def is_finite_number(value: Any) -> bool:
    """Equivalente a ``typeof value === 'number' && Number.isFinite(value)``.

    ``bool`` se excluye a proposito: en JavaScript ``true`` no es un numero.
    """

    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float)) and math.isfinite(value)


def _get_coordinate(point: Any, axis: str) -> Any:
    if isinstance(point, Mapping):
        return point.get(axis)
    return getattr(point, axis, None)


def _coordinate_at(vector: Sequence[float], landmark_index: int) -> Tuple[float, float, float]:
    offset = landmark_index * 3
    return (vector[offset], vector[offset + 1], vector[offset + 2])


def _midpoint(vector: Sequence[float], indices: Sequence[int]) -> Tuple[float, float, float]:
    points = [_coordinate_at(vector, index) for index in indices]
    if not points:
        raise PoseVectorError("La lista de indices de centro no puede estar vacia.", "EMPTY_INDICES")
    return tuple(  # type: ignore[return-value]
        sum(point[axis] for point in points) / len(points) for axis in range(3)
    )


def _distance(a: Sequence[float], b: Sequence[float], use_z: bool) -> float:
    dz = (a[2] - b[2]) if use_z else 0.0
    return math.hypot(a[0] - b[0], a[1] - b[1], dz)


def validate_pose_vector(vector: Any) -> ValidationResult:
    """Valida un vector de 99 valores sin lanzar excepciones.

    Devuelve siempre un ``ValidationResult`` para poder mostrar el motivo.
    """

    if not isinstance(vector, (list, tuple)):
        return ValidationResult(False, ("El vector debe ser un arreglo de numeros.",))

    errors: List[str] = []
    if len(vector) != POSE_VECTOR_LENGTH:
        errors.append(
            f"Se esperaban {POSE_VECTOR_LENGTH} valores (33 landmarks x 3) "
            f"y se recibieron {len(vector)}."
        )

    invalid = [index for index, value in enumerate(vector) if not is_finite_number(value)]
    if invalid:
        preview = ", ".join(str(index) for index in invalid[:8])
        suffix = "..." if len(invalid) > 8 else ""
        errors.append(
            f"Hay {len(invalid)} valores ausentes, NaN o Infinity "
            f"(indices: {preview}{suffix})."
        )

    return ValidationResult(not errors, tuple(errors))


def extract_pose_vector(landmarks: Any) -> List[float]:
    """Convierte 33 landmarks en el vector plano de 99 valores.

    Acepta objetos con atributos ``x``/``y``/``z`` (``NormalizedLandmark`` de
    MediaPipe) o diccionarios. Lanza ``PoseVectorError`` si falta un landmark o
    algun valor no es finito: nunca rellena huecos con ceros.
    """

    if not isinstance(landmarks, (list, tuple)):
        raise PoseVectorError("Los landmarks deben ser un arreglo.", "NOT_ARRAY")
    if len(landmarks) != POSE_LANDMARK_COUNT:
        raise PoseVectorError(
            f"Se esperaban {POSE_LANDMARK_COUNT} landmarks y se recibieron {len(landmarks)}.",
            "WRONG_LANDMARK_COUNT",
        )

    vector: List[float] = []
    for index, point in enumerate(landmarks):
        if point is None or not (isinstance(point, Mapping) or hasattr(point, "x")):
            raise PoseVectorError(
                f"Falta el landmark {index} ({LANDMARK_NAMES[index]}).",
                "MISSING_LANDMARK",
            )
        for axis in ("x", "y", "z"):
            value = _get_coordinate(point, axis)
            if not is_finite_number(value):
                raise PoseVectorError(
                    f"El landmark {index} ({LANDMARK_NAMES[index]}) tiene un valor "
                    f"invalido en {axis}.",
                    "INVALID_COORDINATE",
                )
            vector.append(float(value))

    return vector


def extract_visibility_vector(landmarks: Any) -> List[float]:
    """Extrae las 33 visibilidades en el mismo orden que los landmarks.

    Un valor ausente se representa como 0 (sin visibilidad), nunca como 1.
    """

    if not isinstance(landmarks, (list, tuple)) or len(landmarks) != POSE_LANDMARK_COUNT:
        raise PoseVectorError(
            f"Se esperaban {POSE_LANDMARK_COUNT} landmarks para extraer visibilidades.",
            "WRONG_LANDMARK_COUNT",
        )

    visibilities: List[float] = []
    for index, point in enumerate(landmarks):
        visibility = _get_coordinate(point, "visibility")
        if point is None or not is_finite_number(visibility):
            raise PoseVectorError(
                f"El landmark {index} ({LANDMARK_NAMES[index]}) no tiene visibilidad numerica.",
                "INVALID_VISIBILITY",
            )
        visibilities.append(max(0.0, min(1.0, float(visibility))))

    return visibilities


def _resolve_scale(
    vector: Sequence[float],
    shoulder_indices: Sequence[int],
    hip_indices: Sequence[int],
    use_z_for_scale: bool,
    epsilon: float,
) -> Tuple[float, str]:
    shoulder_mid = _midpoint(vector, shoulder_indices)
    hip_mid = _midpoint(vector, hip_indices)
    torso = _distance(shoulder_mid, hip_mid, use_z_for_scale)
    if torso >= epsilon:
        return torso, "torso"

    # Respaldo: anchura de cadera. Solo se usa si el torso degenera (por ejemplo,
    # una persona tumbada o un recorte parcial).
    hip_width = _distance(
        _coordinate_at(vector, LANDMARK["LEFT_HIP"]),
        _coordinate_at(vector, LANDMARK["RIGHT_HIP"]),
        use_z_for_scale,
    )
    if hip_width >= epsilon:
        return hip_width, "hip-width"

    return 0.0, "none"


def normalize_pose_vector(
    vector: Any,
    *,
    center_indices: Optional[Sequence[int]] = None,
    shoulder_indices: Optional[Sequence[int]] = None,
    hip_indices: Optional[Sequence[int]] = None,
    use_z_for_scale: Optional[bool] = None,
    epsilon: Optional[float] = None,
) -> NormalizationResult:
    """Normaliza un vector de 99 valores igual que ``normalizePoseVector``.

    - Centra X/Y/Z en el punto medio de la cadera.
    - Escala por la distancia hombro-cadera (o anchura de cadera como respaldo).
    - Si la escala es cero devuelve el vector centrado con ``normalized=False`` y
      ``scale=0``, sin dividir ni generar NaN.

    Limitacion: reduce traslacion y tamano aparente, pero no corrige por si sola
    la perspectiva, la rotacion del cuerpo ni la distorsion de la lente.
    """

    validation = validate_pose_vector(vector)
    if not validation.valid:
        raise PoseVectorError(" ".join(validation.errors), "INVALID_VECTOR")

    center_indices = tuple(
        center_indices if center_indices is not None else DEFAULT_NORMALIZATION["center_indices"]
    )
    shoulder_indices = tuple(
        shoulder_indices
        if shoulder_indices is not None
        else DEFAULT_NORMALIZATION["shoulder_indices"]
    )
    hip_indices = tuple(
        hip_indices if hip_indices is not None else DEFAULT_NORMALIZATION["hip_indices"]
    )
    if use_z_for_scale is None:
        use_z_for_scale = DEFAULT_NORMALIZATION["use_z_for_scale"]

    resolved_epsilon = (
        float(epsilon)
        if is_finite_number(epsilon) and float(epsilon) > 0
        else float(DEFAULT_NORMALIZATION["epsilon"])
    )

    center = _midpoint(vector, center_indices)
    centered = [
        value - center[index % 3] for index, value in enumerate(vector)
    ]

    scale, source = _resolve_scale(
        vector,
        shoulder_indices=shoulder_indices,
        hip_indices=hip_indices,
        use_z_for_scale=bool(use_z_for_scale),
        epsilon=resolved_epsilon,
    )

    if scale == 0:
        return NormalizationResult(
            vector=tuple(centered),
            normalized=False,
            scale=0.0,
            center=center,
            scale_source=source,
            epsilon=resolved_epsilon,
        )

    return NormalizationResult(
        vector=tuple(value / scale for value in centered),
        normalized=True,
        scale=scale,
        center=center,
        scale_source=source,
        epsilon=resolved_epsilon,
    )


def round_half_up(value: float, decimals: int = 6) -> float:
    """``Math.round`` de JavaScript para valores finitos.

    Python usa redondeo bancario; la exportacion del frontend usa ``Math.round``
    (mitad hacia +infinito). Se replica para que los JSON coincidan.
    """

    if not is_finite_number(value):
        raise PoseVectorError(f"No se puede redondear un valor no finito: {value!r}.", "INVALID_ROUND")
    factor = 10**decimals
    return math.floor(float(value) * factor + 0.5) / factor


def round_vector(vector: Sequence[float], decimals: int = 6) -> List[float]:
    return [round_half_up(value, decimals) for value in vector]
