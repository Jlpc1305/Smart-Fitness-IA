"""Construccion de muestras de dataset a partir de landmarks.

Convierte landmarks validados en una muestra con:

- vector normalizado de 99 valores (contrato compartido con el frontend);
- etiqueta original y clave canonica derivada de ella (sin inventar clases);
- identificadores de origen: ``source_id``, ``participant_id``, ``group_id``;
- ruta de origen y ``preprocessing_version``;
- metadatos de normalizacion y visibilidad.

No genera etiquetas de tecnica correcta/incorrecta. La etiqueta siempre procede
del dataset de origen.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from .landmarks import (
    DEFAULT_MIN_VISIBILITY,
    LandmarkValidation,
    validate_landmarks,
)
from .pose_contract import (
    KEY_LANDMARKS,
    POSE_LANDMARK_COUNT,
    PREPROCESSING_VERSION,
    extract_pose_vector,
    extract_visibility_vector,
    normalize_pose_vector,
)


class LandmarkValidationError(ValueError):
    """La muestra no cumple la politica de visibilidad/coordenadas."""

    def __init__(self, report: LandmarkValidation) -> None:
        super().__init__(" ".join(report.issues))
        self.report = report


def canonicalize_label(raw: str) -> str:
    """Clave de clase estable sin inventar etiquetas.

    Solo recorta, colapsa espacios y pasa a minusculas. En el dataset de Zenodo
    las carpetas aparecen como ``Bad back`` y ``Bad Back``; ambas son la misma
    clase y deben agruparse, pero se conserva ``label_original`` para trazabilidad.
    """

    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("La etiqueta debe ser una cadena no vacia.")
    return " ".join(raw.split()).casefold()


def stable_sample_id(
    source_id: str,
    source_path: Optional[str],
    *,
    occurrence: int = 0,
) -> str:
    """Identificador reproducible derivado de la procedencia."""

    payload = f"{source_id}|{source_path or ''}|{occurrence}".encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()[:16]
    return f"{source_id}-{digest}"


def build_sample(
    *,
    landmarks: Any,
    label: str,
    source_id: str,
    participant_id: Optional[str] = None,
    group_id: Optional[str] = None,
    source_path: Optional[str] = None,
    source_split: Optional[str] = None,
    split: Optional[str] = None,
    sample_id: Optional[str] = None,
    occurrence: int = 0,
    min_visibility: float = DEFAULT_MIN_VISIBILITY,
    required_indices: Any = KEY_LANDMARKS,
) -> Dict[str, Any]:
    """Crea una muestra serializable o lanza ``LandmarkValidationError``.

    ``group_id`` debe ser el identificador que no puede cruzar splits (persona,
    video o sesion). Si no se indica, se usa ``participant_id``; si tampoco
    existe, queda en ``None`` y la separacion documentara el riesgo de fuga.
    """

    report = validate_landmarks(
        landmarks,
        min_visibility=min_visibility,
        required_indices=required_indices,
    )
    if not report.valid:
        raise LandmarkValidationError(report)

    vector = extract_pose_vector(landmarks)
    normalization = normalize_pose_vector(vector)
    visibility = extract_visibility_vector(landmarks)

    label_key = canonicalize_label(label)
    resolved_group = group_id if group_id is not None else participant_id
    resolved_sample_id = sample_id or stable_sample_id(
        source_id, source_path, occurrence=occurrence
    )

    return {
        "sample_id": resolved_sample_id,
        "source_id": source_id,
        "participant_id": participant_id,
        "group_id": resolved_group,
        "label": label_key,
        "label_original": label,
        "split": split,
        "source_split": source_split,
        "source_path": source_path,
        "preprocessing_version": PREPROCESSING_VERSION,
        "vector_kind": "normalized",
        "landmark_count": POSE_LANDMARK_COUNT,
        "visibility_min": round(min(visibility), 6),
        "mean_visibility": round(report.mean_visibility, 6),
        "normalized": normalization.normalized,
        "scale": normalization.scale,
        "scale_source": normalization.scale_source,
        "normalization_epsilon": normalization.epsilon,
        "center": list(normalization.center),
        "features": list(normalization.vector),
    }


def build_sample_from_frontend_frame(
    frame: Mapping[str, Any],
    *,
    label: str,
    source_id: str,
    participant_id: Optional[str] = None,
    group_id: Optional[str] = None,
    source_path: Optional[str] = None,
    source_split: Optional[str] = None,
    split: Optional[str] = None,
    sample_id: Optional[str] = None,
    min_visibility: float = DEFAULT_MIN_VISIBILITY,
) -> Dict[str, Any]:
    """Reprocesa un frame exportado por la app con el contrato de Python.

    Se recomputa la normalizacion desde los landmarks (redondeados a 6 decimales
    en el JSON) en lugar de confiar en ``normalized_vector``. La diferencia con
    el valor original es del orden de 1e-6 y esta cubierta por las pruebas de
    paridad.
    """

    from .landmarks import landmarks_from_frontend_frame

    landmarks = landmarks_from_frontend_frame(frame)
    return build_sample(
        landmarks=landmarks,
        label=label,
        source_id=source_id,
        participant_id=participant_id,
        group_id=group_id,
        source_path=source_path,
        source_split=source_split,
        split=split,
        sample_id=sample_id,
        min_visibility=min_visibility,
    )


def load_frontend_dataset(path: str | Path) -> Dict[str, Any]:
    """Carga el JSON exportado por ``poseDataset.js`` sin modificar el archivo."""

    dataset_path = Path(path)
    with dataset_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, Mapping) or "frames" not in payload:
        raise ValueError("El archivo no parece un dataset exportado por la app.")
    return dict(payload)


def iter_frontend_frames(dataset: Mapping[str, Any]) -> Iterable[Dict[str, Any]]:
    frames = dataset.get("frames")
    if not isinstance(frames, list):
        raise ValueError("El dataset no contiene una lista 'frames'.")
    for frame in frames:
        if isinstance(frame, Mapping):
            yield dict(frame)
