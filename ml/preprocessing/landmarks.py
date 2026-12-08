"""Validacion y conversion de landmarks de MediaPipe.

Politica de datos ausentes: un landmark invalido o poco visible NO se rellena
con ceros. La muestra se rechaza y se registra el motivo. Rellenar huecos
simularia una postura que la persona no ha realizado.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .pose_contract import (
    KEY_LANDMARKS,
    LANDMARK_NAMES,
    POSE_LANDMARK_COUNT,
    is_finite_number,
)

DEFAULT_MIN_VISIBILITY = 0.5


@dataclass(frozen=True)
class LandmarkValidation:
    detected: bool
    valid: bool
    mean_visibility: float
    missing_visible: Tuple[int, ...]
    invalid_coordinates: Tuple[int, ...]
    invalid_visibility: Tuple[int, ...]
    issues: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "detected": self.detected,
            "valid": self.valid,
            "mean_visibility": self.mean_visibility,
            "missing_visible": list(self.missing_visible),
            "invalid_coordinates": list(self.invalid_coordinates),
            "invalid_visibility": list(self.invalid_visibility),
            "issues": list(self.issues),
        }


def _coordinate(point: Any, axis: str) -> Any:
    if isinstance(point, Mapping):
        return point.get(axis)
    return getattr(point, axis, None)


def validate_landmarks(
    landmarks: Any,
    *,
    min_visibility: float = DEFAULT_MIN_VISIBILITY,
    required_indices: Sequence[int] = KEY_LANDMARKS,
    require_visibility: bool = True,
) -> LandmarkValidation:
    """Valida 33 landmarks para preparar un dataset.

    - Comprueba que hay exactamente 33 puntos y que x/y/z son finitos.
    - Comprueba que la visibilidad es numerica y alcanza ``min_visibility`` en
      las articulaciones requeridas (por defecto las clave de la app).
    - No modifica ni rellena los datos.

    Esta politica es del pipeline de dataset; la app puede seguir mostrando una
    pose con menor visibilidad, pero no se usa para entrenar.
    """

    if not isinstance(landmarks, (list, tuple)) or len(landmarks) != POSE_LANDMARK_COUNT:
        count = len(landmarks) if isinstance(landmarks, (list, tuple)) else 0
        return LandmarkValidation(
            detected=False,
            valid=False,
            mean_visibility=0.0,
            missing_visible=(),
            invalid_coordinates=(),
            invalid_visibility=(),
            issues=(
                f"Se esperaban {POSE_LANDMARK_COUNT} landmarks y se recibieron {count}.",
            ),
        )

    invalid_coordinates: List[int] = []
    invalid_visibility: List[int] = []
    missing_visible: List[int] = []
    visibilities: List[float] = []
    required = set(int(index) for index in required_indices)

    for index, point in enumerate(landmarks):
        if point is None:
            invalid_coordinates.append(index)
            continue
        coordinates = [_coordinate(point, axis) for axis in ("x", "y", "z")]
        if not all(is_finite_number(value) for value in coordinates):
            invalid_coordinates.append(index)

        visibility = _coordinate(point, "visibility")
        if is_finite_number(visibility):
            clipped = max(0.0, min(1.0, float(visibility)))
            visibilities.append(clipped)
            if index in required and clipped < min_visibility:
                missing_visible.append(index)
        else:
            invalid_visibility.append(index)

    issues: List[str] = []
    if invalid_coordinates:
        preview = ", ".join(str(index) for index in invalid_coordinates[:8])
        issues.append(
            f"Coordenadas ausentes o no finitas en {len(invalid_coordinates)} "
            f"landmarks (indices: {preview})."
        )
    if require_visibility and invalid_visibility:
        preview = ", ".join(str(index) for index in invalid_visibility[:8])
        issues.append(
            f"Visibilidad ausente o no numerica en {len(invalid_visibility)} "
            f"landmarks (indices: {preview})."
        )
    if missing_visible:
        preview = ", ".join(
            f"{index} ({LANDMARK_NAMES[index]})" for index in missing_visible[:8]
        )
        issues.append(
            f"Visibilidad menor que {min_visibility} en articulaciones requeridas: "
            f"{preview}."
        )

    mean_visibility = (
        sum(visibilities) / len(visibilities) if visibilities else 0.0
    )
    valid = not issues

    return LandmarkValidation(
        detected=True,
        valid=valid,
        mean_visibility=mean_visibility,
        missing_visible=tuple(missing_visible),
        invalid_coordinates=tuple(invalid_coordinates),
        invalid_visibility=tuple(invalid_visibility),
        issues=tuple(issues),
    )


def landmarks_to_dicts(landmarks: Any) -> List[Dict[str, Any]]:
    """Serializa los 33 landmarks conservando orden, nombres y visibilidad."""

    if not isinstance(landmarks, (list, tuple)) or len(landmarks) != POSE_LANDMARK_COUNT:
        raise ValueError(f"Se esperaban {POSE_LANDMARK_COUNT} landmarks.")

    serialized: List[Dict[str, Any]] = []
    for index, point in enumerate(landmarks):
        serialized.append(
            {
                "index": index,
                "name": LANDMARK_NAMES[index],
                "x": _coordinate(point, "x"),
                "y": _coordinate(point, "y"),
                "z": _coordinate(point, "z"),
                "visibility": _coordinate(point, "visibility"),
                "presence": _coordinate(point, "presence"),
            }
        )
    return serialized


def landmarks_from_frontend_frame(frame: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Reconstruye landmarks desde un frame del JSON exportado por el frontend.

    El JSON de ``poseDataset.js`` guarda ``landmarks`` como lista de objetos con
    ``index``, ``name``, ``x``, ``y``, ``z`` y ``visibility``. Se ordena por
    ``index`` y se verifica que los nombres coincidan con el contrato.
    """

    if not isinstance(frame, Mapping):
        raise ValueError("El frame debe ser un objeto.")
    raw = frame.get("landmarks")
    if not isinstance(raw, list) or len(raw) != POSE_LANDMARK_COUNT:
        count = len(raw) if isinstance(raw, list) else 0
        raise ValueError(
            f"El frame debe contener {POSE_LANDMARK_COUNT} landmarks y contiene {count}."
        )

    try:
        ordered = sorted(raw, key=lambda item: int(item.get("index", -1)))
        actual_indices = [int(item.get("index", -1)) for item in ordered]
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError(
            "Cada landmark del frame debe tener un indice entero 0..32."
        ) from error
    expected_indices = list(range(POSE_LANDMARK_COUNT))
    if actual_indices != expected_indices:
        raise ValueError("Los indices de landmarks no cubren 0..32 exactamente.")

    landmarks: List[Dict[str, Any]] = []
    for index, item in enumerate(ordered):
        name = item.get("name")
        if name is not None and name != LANDMARK_NAMES[index]:
            raise ValueError(
                f"El landmark {index} se llama {name!r} y el contrato espera "
                f"{LANDMARK_NAMES[index]!r}."
            )
        landmarks.append(
            {
                "x": item.get("x"),
                "y": item.get("y"),
                "z": item.get("z"),
                "visibility": item.get("visibility"),
            }
        )
    return landmarks


def landmarks_from_mediapipe_result(result: Any) -> Optional[List[Dict[str, Any]]]:
    """Convierte el resultado de MediaPipe Pose Landmarker a diccionarios.

    Devuelve ``None`` si no hay persona. No rellena puntos ausentes: si el
    resultado trae menos de 33 landmarks, la validacion posterior lo rechaza.
    """

    pose_landmarks = getattr(result, "pose_landmarks", None)
    if not pose_landmarks:
        return None
    first_person = pose_landmarks[0]
    converted: List[Dict[str, Any]] = []
    for landmark in first_person:
        converted.append(
            {
                "x": getattr(landmark, "x", None),
                "y": getattr(landmark, "y", None),
                "z": getattr(landmark, "z", None),
                "visibility": getattr(landmark, "visibility", None),
                "presence": getattr(landmark, "presence", None),
            }
        )
    return converted
