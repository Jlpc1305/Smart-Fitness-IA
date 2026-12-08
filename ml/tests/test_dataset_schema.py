"""Pruebas del esquema CSV/JSON, etiquetas y manifiesto."""

from __future__ import annotations

import csv
import json
import math

import pytest

from ml.datasets.schema import (
    DATASET_FORMAT_VERSION,
    FEATURE_COLUMNS,
    DatasetValidationError,
    build_manifest,
    class_mapping,
    derive_classes,
    read_samples_csv,
    read_samples_json,
    validate_samples,
    write_samples_csv,
    write_samples_json,
)
from ml.preprocessing.pose_contract import POSE_VECTOR_LENGTH, PREPROCESSING_VERSION
from _helpers import make_sample


def _samples():
    return [
        make_sample(0, label="Good", split="train", source_split="train"),
        make_sample(1, label="Bad Back", split="validation", source_split="train"),
        make_sample(2, label="Bad back", split="test", source_split="test"),
        make_sample(3, label="Bad Heel", split="train", source_split="train"),
    ]


def test_feature_columns_follow_contract():
    assert len(FEATURE_COLUMNS) == POSE_VECTOR_LENGTH == 99
    assert FEATURE_COLUMNS[0] == "n000"
    assert FEATURE_COLUMNS[-1] == "n098"


def test_classes_group_case_and_spacing_variants_without_inventing_labels():
    samples = _samples()
    classes = derive_classes(samples)
    assert classes == ["bad back", "bad heel", "good"]
    assert class_mapping(classes) == {"bad back": 0, "bad heel": 1, "good": 2}
    # La etiqueta original se conserva.
    originals = {sample["label_original"] for sample in samples}
    assert originals == {"Good", "Bad Back", "Bad back", "Bad Heel"}


def test_csv_roundtrip_preserves_features_labels_and_provenance(tmp_path):
    samples = _samples()
    classes = derive_classes(samples)
    path = write_samples_csv(samples, tmp_path / "dataset.csv")
    restored = read_samples_csv(path, classes=classes)

    assert len(restored) == len(samples)
    for original, copy in zip(samples, restored):
        assert copy["sample_id"] == original["sample_id"]
        assert copy["source_id"] == original["source_id"]
        assert copy["participant_id"] == original["participant_id"]
        assert copy["group_id"] == original["group_id"]
        assert copy["label"] == original["label"]
        assert copy["label_original"] == original["label_original"]
        assert copy["split"] == original["split"]
        assert copy["source_split"] == original["source_split"]
        assert copy["source_path"] == original["source_path"]
        assert copy["preprocessing_version"] == PREPROCESSING_VERSION
        assert copy["normalized"] is True
        assert copy["center"] == original["center"]
        assert copy["features"] == original["features"]


def test_json_roundtrip(tmp_path):
    samples = _samples()
    path = write_samples_json(samples, tmp_path / "dataset.json")
    restored = read_samples_json(path)
    assert [sample["sample_id"] for sample in restored] == [
        sample["sample_id"] for sample in samples
    ]
    assert restored[0]["features"] == samples[0]["features"]


def test_non_finite_features_are_rejected(tmp_path):
    sample = make_sample(0, label="good", split="train")
    sample["features"][3] = math.nan
    issues = validate_samples([sample])
    assert any("no finitas" in issue for issue in issues)
    with pytest.raises(DatasetValidationError):
        write_samples_csv([sample], tmp_path / "bad.csv")


def test_duplicate_sample_id_is_rejected():
    first = make_sample(0, label="good", split="train")
    second = dict(first)
    issues = validate_samples([first, second])
    assert any("duplicado" in issue for issue in issues)


def test_unknown_label_outside_classes_is_rejected():
    sample = make_sample(0, label="excellent", split="train")
    issues = validate_samples([sample], classes=["good", "bad"])
    assert any("no esta en classes" in issue for issue in issues)


def test_missing_feature_column_is_detected(tmp_path):
    samples = _samples()
    path = write_samples_csv(samples, tmp_path / "dataset.csv")

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = [name for name in reader.fieldnames if name != "n042"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(DatasetValidationError, match="n042"):
        read_samples_csv(path, classes=derive_classes(samples))


def test_manifest_records_contract_labels_and_limitations():
    samples = _samples()
    manifest = build_manifest(samples)
    assert manifest["dataset_format_version"] == DATASET_FORMAT_VERSION
    assert manifest["preprocessing_version"] == PREPROCESSING_VERSION
    assert manifest["vector_length"] == 99
    assert manifest["feature_columns"] == list(FEATURE_COLUMNS)
    assert manifest["classes"] == ["bad back", "bad heel", "good"]
    assert manifest["class_mapping"] == {"bad back": 0, "bad heel": 1, "good": 2}
    assert manifest["sample_count"] == 4
    assert manifest["label_counts"] == {"bad back": 2, "bad heel": 1, "good": 1}
    assert manifest["split_counts"] == {"train": 2, "validation": 1, "test": 1}
    assert manifest["has_participant_ids"] is True
    assert manifest["normalization"]["extra_scaler"] is None
    assert manifest["limitations"] == []


def test_manifest_flags_missing_participant_ids():
    sample = make_sample(0, label="good", split="train", participant_id=None)
    manifest = build_manifest([sample])
    assert manifest["has_participant_ids"] is False
    assert any("participant_id" in item for item in manifest["limitations"])


def test_manifest_is_json_serializable():
    manifest = build_manifest(_samples())
    encoded = json.dumps(manifest, ensure_ascii=False)
    assert "bad back" in encoded
