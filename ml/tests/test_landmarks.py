"""Pruebas de validacion de landmarks y de la politica de datos ausentes."""

from __future__ import annotations

import math

import pytest

from ml.preprocessing.export import LandmarkValidationError, build_sample
from ml.preprocessing.landmarks import (
    landmarks_from_frontend_frame,
    landmarks_to_dicts,
    validate_landmarks,
)
from ml.preprocessing.pose_contract import extract_pose_vector
from _helpers import make_landmarks


def test_valid_landmarks_pass_dataset_policy():
    report = validate_landmarks(make_landmarks())
    assert report.detected is True
    assert report.valid is True
    assert report.issues == ()
    assert report.mean_visibility == pytest.approx(0.9, abs=0.1)


def test_low_visibility_on_required_joint_is_rejected():
    landmarks = make_landmarks()
    landmarks[25]["visibility"] = 0.2  # left_knee
    report = validate_landmarks(landmarks)
    assert report.valid is False
    assert 25 in report.missing_visible
    assert any("left_knee" in issue for issue in report.issues)


def test_non_finite_coordinate_is_rejected():
    landmarks = make_landmarks()
    landmarks[3]["y"] = math.inf
    report = validate_landmarks(landmarks)
    assert report.valid is False
    assert 3 in report.invalid_coordinates


def test_missing_visibility_is_not_filled():
    landmarks = make_landmarks()
    landmarks[10]["visibility"] = None
    report = validate_landmarks(landmarks)
    assert report.valid is False
    assert 10 in report.invalid_visibility

    # Si no se exige visibilidad, el punto 10 no es requerido y la pose sigue
    # siendo valida para coordenadas. El dato ausente se sigue registrando: no
    # se rellena con 0 ni con 1.
    relaxed = validate_landmarks(landmarks, require_visibility=False)
    assert relaxed.valid is True
    assert relaxed.issues == ()
    assert 10 in relaxed.invalid_visibility


def test_wrong_landmark_count_is_not_detected():
    report = validate_landmarks(make_landmarks()[:10])
    assert report.detected is False
    assert report.valid is False
    assert "33" in report.issues[0]


def test_serialization_preserves_names_and_order():
    serialized = landmarks_to_dicts(make_landmarks())
    assert len(serialized) == 33
    assert serialized[0]["name"] == "nose"
    assert serialized[23]["name"] == "left_hip"
    assert [item["index"] for item in serialized] == list(range(33))


def test_frontend_frame_roundtrip():
    original = make_landmarks()
    frame = {"landmarks": landmarks_to_dicts(original)}
    restored = landmarks_from_frontend_frame(frame)
    assert extract_pose_vector(restored) == extract_pose_vector(original)


def test_frontend_frame_rejects_wrong_names():
    frame = {"landmarks": landmarks_to_dicts(make_landmarks())}
    frame["landmarks"][0]["name"] = "cabeza"
    with pytest.raises(ValueError, match="contrato espera"):
        landmarks_from_frontend_frame(frame)


def test_build_sample_rejects_and_does_not_mutate_landmarks():
    landmarks = make_landmarks()
    landmarks[27]["visibility"] = 0.1
    snapshot = [dict(point) for point in landmarks]
    with pytest.raises(LandmarkValidationError):
        build_sample(landmarks=landmarks, label="good", source_id="test")
    assert landmarks == snapshot

    with pytest.raises(LandmarkValidationError):
        build_sample(
            landmarks=make_landmarks(),
            label="good",
            source_id="test",
            min_visibility=1.01,
        )
