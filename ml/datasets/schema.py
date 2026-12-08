"""Esquema, validacion e intercambio del dataset intermedio de ML.

Formato canonico: CSV con una fila por muestra.

- Metadatos de trazabilidad en columnas con nombre.
- 99 features normalizadas en ``n000``..``n098`` (orden del contrato de pose).
- No hay scaler adicional: la unica normalizacion es la del contrato
  ``pose-vector-3a.1``. Esto garantiza que el vector de entrenamiento sea el
  mismo que produce el frontend.

Tambien se puede exportar un JSON con la misma informacion y ``features`` como
lista, util para inspeccion o para el notebook de Kaggle.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ..preprocessing.pose_contract import (
    POSE_VECTOR_LENGTH,
    PREPROCESSING_VERSION,
    is_finite_number,
)
from ..preprocessing.export import canonicalize_label

DATASET_FORMAT_VERSION = "smartfit-ml-dataset/1.0"
FEATURE_PREFIX = "n"
FEATURE_COLUMNS: Tuple[str, ...] = tuple(
    f"{FEATURE_PREFIX}{index:03d}" for index in range(POSE_VECTOR_LENGTH)
)
ALLOWED_SPLITS: Tuple[str, ...] = ("train", "validation", "test")

METADATA_COLUMNS: Tuple[str, ...] = (
    "sample_id",
    "source_id",
    "participant_id",
    "group_id",
    "label",
    "label_original",
    "split",
    "source_split",
    "source_path",
    "exercise",
    "view",
    "preprocessing_version",
    "vector_kind",
    "landmark_count",
    "visibility_min",
    "mean_visibility",
    "normalized",
    "scale",
    "scale_source",
    "normalization_epsilon",
    "center_x",
    "center_y",
    "center_z",
)

CSV_COLUMNS: Tuple[str, ...] = METADATA_COLUMNS + FEATURE_COLUMNS
REQUIRED_SAMPLE_FIELDS: Tuple[str, ...] = (
    "sample_id",
    "source_id",
    "label",
    "preprocessing_version",
    "features",
)


class DatasetValidationError(ValueError):
    def __init__(self, issues: Sequence[str]) -> None:
        super().__init__(" ".join(issues))
        self.issues = tuple(issues)


def _format_number(value: Any) -> str:
    """Serializa floats con precision de ida y vuelta (repr de Python)."""

    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        if not is_finite_number(value):
            raise DatasetValidationError((f"Valor no finito en la exportacion: {value!r}",))
        return repr(value)
    return str(value)


def _parse_optional_float(value: Any, field: str) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError) as error:
        raise DatasetValidationError((f"{field} no es numerico: {value!r}",)) from error
    if not is_finite_number(parsed):
        raise DatasetValidationError((f"{field} no es finito: {value!r}",))
    return parsed


def _parse_bool(value: Any, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if value in (1, "1", "true", "True", "TRUE"):
        return True
    if value in (0, "0", "false", "False", "FALSE"):
        return False
    raise DatasetValidationError((f"{field} no es booleano: {value!r}",))


def sample_to_row(sample: Mapping[str, Any]) -> Dict[str, str]:
    features = sample.get("features")
    if not isinstance(features, (list, tuple)) or len(features) != POSE_VECTOR_LENGTH:
        raise DatasetValidationError(
            (
                f"{sample.get('sample_id')}: se esperaban {POSE_VECTOR_LENGTH} "
                f"features y se recibieron "
                f"{len(features) if isinstance(features, (list, tuple)) else 0}.",
            )
        )
    center = sample.get("center") or (0.0, 0.0, 0.0)
    if len(center) != 3:
        raise DatasetValidationError((f"{sample.get('sample_id')}: center debe tener 3 valores.",))

    row: Dict[str, str] = {
        "sample_id": str(sample.get("sample_id", "")),
        "source_id": str(sample.get("source_id", "")),
        "participant_id": "" if sample.get("participant_id") is None else str(sample["participant_id"]),
        "group_id": "" if sample.get("group_id") is None else str(sample["group_id"]),
        "label": str(sample.get("label", "")),
        "label_original": str(sample.get("label_original", "")),
        "split": "" if sample.get("split") is None else str(sample["split"]),
        "source_split": "" if sample.get("source_split") is None else str(sample["source_split"]),
        "source_path": "" if sample.get("source_path") is None else str(sample["source_path"]),
        "exercise": "" if sample.get("exercise") is None else str(sample["exercise"]),
        "view": "" if sample.get("view") is None else str(sample["view"]),
        "preprocessing_version": str(sample.get("preprocessing_version", "")),
        "vector_kind": str(sample.get("vector_kind", "normalized")),
        "landmark_count": _format_number(sample.get("landmark_count", 33)),
        "visibility_min": _format_number(sample.get("visibility_min")),
        "mean_visibility": _format_number(sample.get("mean_visibility")),
        "normalized": _format_number(sample.get("normalized", True)),
        "scale": _format_number(sample.get("scale")),
        "scale_source": str(sample.get("scale_source", "")),
        "normalization_epsilon": _format_number(sample.get("normalization_epsilon")),
        "center_x": _format_number(center[0]),
        "center_y": _format_number(center[1]),
        "center_z": _format_number(center[2]),
    }
    for column, value in zip(FEATURE_COLUMNS, features):
        row[column] = _format_number(value)
    return row


def row_to_sample(row: Mapping[str, Any]) -> Dict[str, Any]:
    features = [
        _parse_optional_float(row.get(column), column) for column in FEATURE_COLUMNS
    ]
    if any(value is None for value in features):
        missing = [
            column for column, value in zip(FEATURE_COLUMNS, features) if value is None
        ]
        raise DatasetValidationError(
            (f"Faltan features en columnas: {', '.join(missing[:8])}.",)
        )

    def optional_str(key: str) -> Optional[str]:
        value = row.get(key)
        if value is None or str(value).strip() == "":
            return None
        return str(value)

    center = [
        _parse_optional_float(row.get("center_x"), "center_x"),
        _parse_optional_float(row.get("center_y"), "center_y"),
        _parse_optional_float(row.get("center_z"), "center_z"),
    ]
    if any(value is None for value in center):
        raise DatasetValidationError(("El centro de normalizacion esta incompleto.",))

    return {
        "sample_id": optional_str("sample_id"),
        "source_id": optional_str("source_id"),
        "participant_id": optional_str("participant_id"),
        "group_id": optional_str("group_id"),
        "label": optional_str("label"),
        "label_original": optional_str("label_original"),
        "split": optional_str("split"),
        "source_split": optional_str("source_split"),
        "source_path": optional_str("source_path"),
        "exercise": optional_str("exercise"),
        "view": optional_str("view"),
        "preprocessing_version": optional_str("preprocessing_version"),
        "vector_kind": optional_str("vector_kind"),
        "landmark_count": int(float(row.get("landmark_count", 0) or 0)),
        "visibility_min": _parse_optional_float(row.get("visibility_min"), "visibility_min"),
        "mean_visibility": _parse_optional_float(row.get("mean_visibility"), "mean_visibility"),
        "normalized": _parse_bool(row.get("normalized", "1"), "normalized"),
        "scale": _parse_optional_float(row.get("scale"), "scale"),
        "scale_source": optional_str("scale_source"),
        "normalization_epsilon": _parse_optional_float(
            row.get("normalization_epsilon"), "normalization_epsilon"
        ),
        "center": [float(value) for value in center],
        "features": [float(value) for value in features],
    }


def validate_samples(
    samples: Sequence[Mapping[str, Any]],
    *,
    classes: Optional[Sequence[str]] = None,
    require_split: bool = False,
) -> List[str]:
    """Devuelve la lista de problemas; vacia significa dataset valido."""

    issues: List[str] = []
    seen_ids: set[str] = set()
    class_set = set(classes) if classes is not None else None

    for position, sample in enumerate(samples):
        prefix = f"Muestra {position}"
        for field in REQUIRED_SAMPLE_FIELDS:
            value = sample.get(field)
            missing = (
                value is None
                or (isinstance(value, str) and not value.strip())
                or (isinstance(value, (list, tuple)) and len(value) == 0)
            )
            if missing:
                issues.append(f"{prefix}: falta {field}.")

        sample_id = sample.get("sample_id")
        if sample_id:
            if sample_id in seen_ids:
                issues.append(f"{prefix}: sample_id duplicado {sample_id!r}.")
            seen_ids.add(str(sample_id))

        features = sample.get("features")
        if not isinstance(features, (list, tuple)):
            issues.append(f"{prefix}: features no es una lista.")
        else:
            if len(features) != POSE_VECTOR_LENGTH:
                issues.append(
                    f"{prefix}: {len(features)} features en lugar de {POSE_VECTOR_LENGTH}."
                )
            invalid = [i for i, value in enumerate(features) if not is_finite_number(value)]
            if invalid:
                issues.append(
                    f"{prefix}: features no finitas en indices {invalid[:8]}."
                )

        label = sample.get("label")
        if isinstance(label, str) and label:
            try:
                expected = canonicalize_label(label)
            except ValueError:
                expected = None
            if expected is not None and expected != label:
                issues.append(
                    f"{prefix}: label {label!r} no esta canonicalizada ({expected!r})."
                )
            if class_set is not None and label not in class_set:
                issues.append(f"{prefix}: label {label!r} no esta en classes.")
        else:
            issues.append(f"{prefix}: label ausente o no textual.")

        version = sample.get("preprocessing_version")
        if version != PREPROCESSING_VERSION:
            issues.append(
                f"{prefix}: preprocessing_version {version!r} distinta de "
                f"{PREPROCESSING_VERSION!r}."
            )

        if sample.get("vector_kind") not in (None, "normalized"):
            issues.append(
                f"{prefix}: vector_kind {sample.get('vector_kind')!r} no es 'normalized'."
            )

        split = sample.get("split")
        if split is not None and split not in ALLOWED_SPLITS:
            issues.append(f"{prefix}: split {split!r} no permitido.")
        if require_split and split is None:
            issues.append(f"{prefix}: falta split.")

        scale = sample.get("scale")
        if scale is not None:
            if not is_finite_number(scale) or scale < 0:
                issues.append(f"{prefix}: scale invalida {scale!r}.")

        center = sample.get("center")
        if center is not None:
            if not isinstance(center, (list, tuple)) or len(center) != 3 or not all(
                is_finite_number(value) for value in center
            ):
                issues.append(f"{prefix}: center debe ser 3 numeros finitos.")

    return issues


def ensure_valid_samples(
    samples: Sequence[Mapping[str, Any]],
    *,
    classes: Optional[Sequence[str]] = None,
    require_split: bool = False,
) -> None:
    issues = validate_samples(samples, classes=classes, require_split=require_split)
    if issues:
        raise DatasetValidationError(issues)


def write_samples_csv(samples: Sequence[Mapping[str, Any]], path: str | Path) -> Path:
    ensure_valid_samples(samples)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_COLUMNS))
        writer.writeheader()
        for sample in samples:
            writer.writerow(sample_to_row(sample))
    return output


def read_samples_csv(
    path: str | Path,
    *,
    classes: Optional[Sequence[str]] = None,
    require_split: bool = False,
) -> List[Dict[str, Any]]:
    source = Path(path)
    with source.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [column for column in CSV_COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise DatasetValidationError(
                (f"Faltan columnas en {source}: {', '.join(missing[:8])}.",)
            )
        samples = [row_to_sample(row) for row in reader]
    ensure_valid_samples(samples, classes=classes, require_split=require_split)
    return samples


def write_samples_json(samples: Sequence[Mapping[str, Any]], path: str | Path) -> Path:
    ensure_valid_samples(samples)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        json.dump(list(samples), handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return output


def read_samples_json(
    path: str | Path,
    *,
    classes: Optional[Sequence[str]] = None,
    require_split: bool = False,
) -> List[Dict[str, Any]]:
    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, list):
        raise DatasetValidationError((f"{source} no contiene una lista de muestras.",))
    samples = [dict(item) for item in payload]
    ensure_valid_samples(samples, classes=classes, require_split=require_split)
    return samples


def derive_classes(samples: Sequence[Mapping[str, Any]]) -> List[str]:
    """Clases ordenadas alfabeticamente a partir de las etiquetas presentes."""

    labels = {str(sample.get("label")) for sample in samples if sample.get("label")}
    if not labels:
        raise DatasetValidationError(("No hay etiquetas para derivar clases.",))
    return sorted(labels)


def class_mapping(classes: Sequence[str]) -> Dict[str, int]:
    """Indice estable por clase. El orden es el de ``classes`` (ordenado)."""

    if len(set(classes)) != len(classes):
        raise DatasetValidationError(("Hay clases duplicadas.",))
    return {label: index for index, label in enumerate(classes)}


def split_counts(samples: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    counts = {split: 0 for split in ALLOWED_SPLITS}
    for sample in samples:
        split = sample.get("split")
        if split in counts:
            counts[split] += 1
    return counts


def label_counts(samples: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for sample in samples:
        label = str(sample.get("label"))
        counts[label] = counts.get(label, 0) + 1
    return dict(sorted(counts.items()))


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(
    samples: Sequence[Mapping[str, Any]],
    *,
    classes: Optional[Sequence[str]] = None,
    split_info: Optional[Mapping[str, Any]] = None,
    extra: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    resolved_classes = list(classes) if classes is not None else derive_classes(samples)
    sources = sorted(
        {
            str(sample.get("source_id"))
            for sample in samples
            if sample.get("source_id")
        }
    )
    participants = {
        str(sample.get("participant_id"))
        for sample in samples
        if sample.get("participant_id")
    }
    manifest: Dict[str, Any] = {
        "dataset_format_version": DATASET_FORMAT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "preprocessing_version": PREPROCESSING_VERSION,
        "vector_length": POSE_VECTOR_LENGTH,
        "feature_columns": list(FEATURE_COLUMNS),
        "label_policy": (
            "Etiquetas tomadas del dataset de origen. label es la clave canonica "
            "(espacios colapsados y minusculas); label_original conserva el texto "
            "exacto. No se generan etiquetas de tecnica."
        ),
        "normalization": {
            "version": PREPROCESSING_VERSION,
            "center": "midpoint(left_hip, right_hip)",
            "scale": "distance_2d(shoulder_midpoint, hip_midpoint)",
            "fallback": "distance_2d(left_hip, right_hip)",
            "use_z_for_scale": False,
            "epsilon": 1e-6,
            "extra_scaler": None,
        },
        "classes": resolved_classes,
        "class_mapping": class_mapping(resolved_classes),
        "sample_count": len(samples),
        "label_counts": label_counts(samples),
        "split_counts": split_counts(samples),
        "sources": sources,
        "participant_count": len(participants),
        "has_participant_ids": bool(participants),
        "split_info": dict(split_info) if split_info is not None else None,
        "limitations": [],
    }
    if not participants:
        manifest["limitations"].append(
            "El dataset no contiene participant_id; no se puede garantizar que "
            "personas distintas no aparezcan en train y test."
        )
    if extra:
        manifest.update(extra)
    return manifest


def write_manifest(manifest: Mapping[str, Any], path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        json.dump(dict(manifest), handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return output


def read_manifest(path: str | Path) -> Dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise DatasetValidationError((f"{path} no contiene un manifiesto JSON.",))
    return payload
