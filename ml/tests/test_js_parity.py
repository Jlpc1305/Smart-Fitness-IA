"""Paridad entre el contrato JavaScript real y la implementacion Python.

El fixture se genera con ``node ml/tools/generate_js_contract_fixture.mjs``,
que empaqueta ``frontend/src/services/poseVector.js`` con esbuild. No se
reimplementa el JavaScript en el test.
"""

from __future__ import annotations

import math

import pytest

from ml.preprocessing.export import build_sample_from_frontend_frame
from ml.preprocessing.landmarks import landmarks_to_dicts
from ml.preprocessing.pose_contract import (
    POSE_VECTOR_LENGTH,
    PREPROCESSING_VERSION,
    extract_pose_vector,
    normalize_pose_vector,
    round_half_up,
    validate_pose_vector,
)
from _helpers import load_fixture


FIXTURE = load_fixture()


def test_fixture_metadata_matches_python_contract():
    assert FIXTURE["preprocessing_version"] == PREPROCESSING_VERSION
    assert FIXTURE["vector_length"] == POSE_VECTOR_LENGTH
    assert "poseVector.js" in FIXTURE["source"]
    assert len(FIXTURE["cases"]) >= 5


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=[case["name"] for case in FIXTURE["cases"]])
def test_extraction_and_normalization_match_javascript(case):
    landmarks = case["landmarks"]
    vector = extract_pose_vector(landmarks)
    assert vector == pytest.approx(case["vector"], abs=1e-9, rel=1e-9)

    result = normalize_pose_vector(vector)
    expected = case["normalization"]

    assert result.normalized is expected["normalized"]
    assert result.scale_source == expected["scaleSource"]
    assert result.epsilon == pytest.approx(expected["epsilon"], abs=0)
    assert result.preprocessing_version == expected["preprocessingVersion"]
    assert result.scale == pytest.approx(expected["scale"], abs=1e-12, rel=1e-12)
    assert result.center == pytest.approx(expected["center"], abs=1e-12, rel=1e-12)
    assert result.vector == pytest.approx(expected["vector"], abs=1e-9, rel=1e-9)
    assert all(math.isfinite(value) for value in result.vector)


@pytest.mark.parametrize(
    "case", FIXTURE["invalid_cases"], ids=[case["name"] for case in FIXTURE["invalid_cases"]]
)
def test_invalid_cases_match_javascript(case):
    result = validate_pose_vector(case["vector"])
    assert result.valid is case["validation"]["valid"]


def test_frontend_export_rounded_vector_reproduces_normalization():
    payload = FIXTURE["frontend_export_compatibility"]
    raw = payload["raw_vector_rounded_6"]
    assert len(raw) == POSE_VECTOR_LENGTH
    assert raw == pytest.approx(payload["raw_vector"], abs=5e-7)

    result = normalize_pose_vector(raw)
    expected = payload["normalization"]
    assert result.normalized is expected["normalized"]
    assert result.scale_source == expected["scale_source"]
    assert result.scale == pytest.approx(expected["scale"], abs=1e-12)
    assert result.center == pytest.approx(expected["center"], abs=1e-12)
    assert result.vector == pytest.approx(
        payload["normalized_from_raw_rounded"], abs=1e-9, rel=1e-9
    )

    rounded = [round_half_up(value, 6) for value in result.vector]
    assert rounded == pytest.approx(
        payload["expected_normalized_rounded_6"], abs=1e-9, rel=0
    )


def test_frontend_frame_reprocessing_matches_contract():
    case = next(item for item in FIXTURE["cases"] if item["name"] == "base")
    frame = {"landmarks": landmarks_to_dicts(case["landmarks"])}
    sample = build_sample_from_frontend_frame(
        frame,
        label="Good",
        source_id="frontend-export",
        source_path="session/frame.json",
    )
    assert sample["label"] == "good"
    assert sample["label_original"] == "Good"
    assert sample["preprocessing_version"] == PREPROCESSING_VERSION
    assert sample["features"] == pytest.approx(
        case["normalization"]["vector"], abs=1e-9, rel=1e-9
    )
