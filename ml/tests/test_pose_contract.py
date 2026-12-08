"""Pruebas del contrato de 99 valores y de la normalizacion."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from ml.preprocessing.pose_contract import (
    DEFAULT_NORMALIZATION,
    LANDMARK,
    LANDMARK_NAMES,
    POSE_LANDMARK_COUNT,
    POSE_VECTOR_LENGTH,
    PREPROCESSING_VERSION,
    PoseVectorError,
    extract_pose_vector,
    extract_visibility_vector,
    normalize_pose_vector,
    round_half_up,
    validate_pose_vector,
)
from _helpers import make_landmarks


def test_vector_length_names_and_version():
    assert POSE_LANDMARK_COUNT == 33
    assert POSE_VECTOR_LENGTH == 99
    assert len(LANDMARK_NAMES) == 33
    assert LANDMARK_NAMES[0] == "nose"
    assert LANDMARK_NAMES[11] == "left_shoulder"
    assert LANDMARK_NAMES[23] == "left_hip"
    assert LANDMARK_NAMES[32] == "right_foot_index"
    assert LANDMARK["LEFT_HIP"] == 23
    assert PREPROCESSING_VERSION == "pose-vector-3a.1"
    assert DEFAULT_NORMALIZATION["epsilon"] == 1e-6
    assert DEFAULT_NORMALIZATION["use_z_for_scale"] is False


def test_extract_vector_order_and_length():
    vector = extract_pose_vector(make_landmarks())
    assert len(vector) == POSE_VECTOR_LENGTH
    assert vector[0:3] == [0.48, 0.1, -0.015]
    # left_shoulder = indice 11 -> offset 33
    assert vector[33:36] == [0.40, 0.30, 0.01]
    # left_hip = indice 23 -> offset 69
    assert vector[69:72] == [0.42, 0.60, 0.02]


def test_extract_accepts_objects_with_attributes():
    landmarks = [
        SimpleNamespace(
            x=point["x"], y=point["y"], z=point["z"], visibility=point["visibility"]
        )
        for point in make_landmarks()
    ]
    assert extract_pose_vector(landmarks) == extract_pose_vector(make_landmarks())
    assert extract_visibility_vector(landmarks)[11] == 0.95


def test_extract_rejects_missing_and_invalid_coordinates():
    landmarks = make_landmarks()
    landmarks[5] = None
    with pytest.raises(PoseVectorError) as error:
        extract_pose_vector(landmarks)
    assert error.value.code == "MISSING_LANDMARK"

    landmarks = make_landmarks()
    landmarks[7]["x"] = math.nan
    with pytest.raises(PoseVectorError) as error:
        extract_pose_vector(landmarks)
    assert error.value.code == "INVALID_COORDINATE"

    with pytest.raises(PoseVectorError) as error:
        extract_pose_vector(make_landmarks()[:32])
    assert error.value.code == "WRONG_LANDMARK_COUNT"


def test_validate_vector_reports_length_and_non_finite():
    assert validate_pose_vector([0.0] * 99).valid is True
    wrong = validate_pose_vector([0.0] * 98)
    assert wrong.valid is False
    assert "99" in wrong.errors[0]

    with_nan = [0.0] * 99
    with_nan[5] = math.nan
    result = validate_pose_vector(with_nan)
    assert result.valid is False
    assert "5" in result.errors[0]

    with_bool = [True] * 99
    assert validate_pose_vector(with_bool).valid is False


def test_normalize_centers_and_scales_with_torso():
    result = normalize_pose_vector(extract_pose_vector(make_landmarks()))
    assert result.normalized is True
    assert result.scale_source == "torso"
    assert result.scale == pytest.approx(0.3, rel=0, abs=1e-12)
    assert result.center == pytest.approx((0.5, 0.6, 0.0), abs=1e-12)
    left_hip = result.vector[69:72]
    assert left_hip == pytest.approx((-0.26666666666666666, 0.0, 0.06666666666666667), abs=1e-12)
    assert result.preprocessing_version == PREPROCESSING_VERSION


def test_normalization_is_translation_and_scale_invariant():
    base = extract_pose_vector(make_landmarks())
    transformed_landmarks = [
        {
            "x": point["x"] * 1.7 + 0.2,
            "y": point["y"] * 1.7 - 0.1,
            "z": point["z"] * 1.7 + 0.05,
            "visibility": point["visibility"],
        }
        for point in make_landmarks()
    ]
    transformed = normalize_pose_vector(extract_pose_vector(transformed_landmarks))
    base_result = normalize_pose_vector(base)
    assert transformed.scale == pytest.approx(base_result.scale * 1.7, rel=1e-12)
    assert transformed.vector == pytest.approx(base_result.vector, abs=1e-12)


def test_z_is_centered_but_not_used_for_default_scale():
    landmarks = [
        {
            "x": point["x"],
            "y": point["y"],
            "z": 0.5 if index in (11, 12) else point["z"],
            "visibility": point["visibility"],
        }
        for index, point in enumerate(make_landmarks())
    ]
    vector = extract_pose_vector(landmarks)
    default = normalize_pose_vector(vector)
    with_z = normalize_pose_vector(vector, use_z_for_scale=True)
    assert default.scale == pytest.approx(0.3, abs=1e-12)
    assert default.scale_source == "torso"
    assert with_z.scale > default.scale
    # El centro Z (caderas) se resta y se escala; no se usa para calcular scale.
    assert default.center[2] == pytest.approx(0.0, abs=1e-12)
    assert default.vector[35] == pytest.approx(0.5 / 0.3, abs=1e-12)


def test_hip_width_fallback_when_torso_degenerates():
    landmarks = make_landmarks()
    landmarks[11] = {"x": 0.5, "y": 0.6, "z": 0.0, "visibility": 0.95}
    landmarks[12] = {"x": 0.5, "y": 0.6, "z": 0.0, "visibility": 0.95}
    result = normalize_pose_vector(extract_pose_vector(landmarks))
    assert result.scale_source == "hip-width"
    assert result.scale == pytest.approx(0.16, abs=1e-12)
    assert result.normalized is True


def test_zero_scale_returns_centered_vector_without_nan():
    landmarks = make_landmarks()
    for index in (11, 12, 23, 24):
        landmarks[index] = {"x": 0.5, "y": 0.5, "z": 0.0, "visibility": 0.95}
    result = normalize_pose_vector(extract_pose_vector(landmarks))
    assert result.scale == 0.0
    assert result.normalized is False
    assert result.scale_source == "none"
    assert len(result.vector) == 99
    assert all(math.isfinite(value) for value in result.vector)


def test_round_half_up_matches_javascript_math_round():
    assert round_half_up(2.5, 0) == 3.0
    assert round_half_up(-2.5, 0) == -2.0
    assert round_half_up(1.2345674, 6) == 1.234567


def test_invalid_vector_raises_in_normalization():
    with pytest.raises(PoseVectorError) as error:
        normalize_pose_vector([0.0] * 98)
    assert error.value.code == "INVALID_VECTOR"
