"""Helpers compartidos por las pruebas (sin dependencias externas)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from ml.preprocessing.export import build_sample

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "js_contract_fixture.json"


def make_landmarks() -> List[Dict[str, Any]]:
    """Misma geometria que el caso ``base`` del fixture JavaScript."""

    landmarks: List[Dict[str, Any]] = []
    for index in range(33):
        landmarks.append(
            {
                "x": 0.5 + ((index % 5) - 2) * 0.01,
                "y": 0.1 + index * 0.02,
                "z": ((index % 7) - 3) * 0.005,
                "visibility": 0.9,
            }
        )
    landmarks[11] = {"x": 0.40, "y": 0.30, "z": 0.01, "visibility": 0.95}
    landmarks[12] = {"x": 0.60, "y": 0.30, "z": -0.01, "visibility": 0.95}
    landmarks[23] = {"x": 0.42, "y": 0.60, "z": 0.02, "visibility": 0.95}
    landmarks[24] = {"x": 0.58, "y": 0.60, "z": -0.02, "visibility": 0.95}
    landmarks[25] = {"x": 0.44, "y": 0.75, "z": 0.01, "visibility": 0.9}
    landmarks[26] = {"x": 0.56, "y": 0.75, "z": -0.01, "visibility": 0.9}
    landmarks[27] = {"x": 0.44, "y": 0.92, "z": 0.02, "visibility": 0.9}
    landmarks[28] = {"x": 0.56, "y": 0.92, "z": -0.02, "visibility": 0.9}
    landmarks[29] = {"x": 0.43, "y": 0.97, "z": 0.0, "visibility": 0.85}
    landmarks[30] = {"x": 0.57, "y": 0.97, "z": 0.0, "visibility": 0.85}
    landmarks[31] = {"x": 0.38, "y": 0.99, "z": 0.01, "visibility": 0.8}
    landmarks[32] = {"x": 0.62, "y": 0.99, "z": -0.01, "visibility": 0.8}
    return landmarks


def make_sample(
    index: int = 0,
    *,
    label: str = "good",
    source_id: str = "test-source",
    participant_id: Optional[str] = "subject_001",
    group_id: Optional[str] = None,
    source_path: Optional[str] = None,
    source_split: Optional[str] = None,
    split: Optional[str] = None,
    occurrence: int = 0,
) -> Dict[str, Any]:
    return build_sample(
        landmarks=make_landmarks(),
        label=label,
        source_id=source_id,
        participant_id=participant_id,
        group_id=group_id,
        source_path=source_path or f"images/{index}.jpg",
        source_split=source_split,
        split=split,
        occurrence=occurrence,
    )


def make_plain_sample(
    index: int,
    *,
    label: str,
    group_id: Optional[str] = None,
    source_split: Optional[str] = None,
    split: Optional[str] = None,
) -> Dict[str, Any]:
    """Muestra minima para probar splits sin construir features."""

    return {
        "sample_id": f"sample-{index:04d}",
        "source_id": "synthetic",
        "participant_id": group_id,
        "group_id": group_id,
        "label": label,
        "source_split": source_split,
        "split": split,
    }


def load_fixture() -> Dict[str, Any]:
    with FIXTURE_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)
