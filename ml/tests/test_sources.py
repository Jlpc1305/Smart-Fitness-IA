"""Pruebas de lectura de estructuras de datasets (sin descargar datos)."""

from __future__ import annotations

import pytest

from ml.datasets.sources import (
    DatasetLayoutError,
    iter_mendeley_videos,
    iter_zenodo_images,
)


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"stub")


def test_zenodo_layout_labels_splits_and_no_participants(tmp_path):
    _touch(tmp_path / "train" / "Good" / "a.jpg")
    _touch(tmp_path / "train" / "Bad back" / "b.jpg")
    _touch(tmp_path / "test" / "Bad Back" / "c.jpg")
    _touch(tmp_path / "unrelated" / "ignored.jpg")

    items = list(iter_zenodo_images(tmp_path))
    assert len(items) == 3
    by_name = {item.path.name: item for item in items}
    assert by_name["a.jpg"].label_original == "Good"
    assert by_name["a.jpg"].source_split == "train"
    assert by_name["b.jpg"].label_original == "Bad back"
    assert by_name["c.jpg"].source_split == "test"
    assert all(item.participant_id is None for item in items)


def test_zenodo_wrong_layout_raises(tmp_path):
    _touch(tmp_path / "images" / "a.jpg")
    with pytest.raises(DatasetLayoutError, match="estructura"):
        list(iter_zenodo_images(tmp_path))


def test_mendeley_subject_wise_layout_filters_exercise(tmp_path):
    root = tmp_path / "Dataset Subject-wise"
    _touch(root / "subject_001" / "squat" / "good" / "front" / "a.mp4")
    _touch(root / "subject_002" / "squat" / "bad" / "side" / "b.mp4")
    _touch(root / "subject_001" / "pushup" / "good" / "front" / "ignored.mp4")

    items = list(iter_mendeley_videos(root, exercise="squat"))
    assert len(items) == 2
    by_name = {item.path.name: item for item in items}
    assert by_name["a.mp4"].participant_id == "subject_001"
    assert by_name["a.mp4"].label_original == "good"
    assert by_name["a.mp4"].view == "front"
    assert by_name["b.mp4"].participant_id == "subject_002"
    assert by_name["b.mp4"].label_original == "bad"
    assert by_name["b.mp4"].view == "side"


def test_mendeley_wrong_layout_raises(tmp_path):
    _touch(tmp_path / "videos" / "a.mp4")
    with pytest.raises(DatasetLayoutError, match="Subject-wise"):
        list(iter_mendeley_videos(tmp_path))
