"""Pruebas de etiquetas y clases: sin etiquetas inventadas."""

from __future__ import annotations

import pytest

from ml.datasets.schema import (
    DatasetValidationError,
    class_mapping,
    derive_classes,
    validate_samples,
)
from ml.preprocessing.export import canonicalize_label
from _helpers import make_sample


def test_canonicalize_label_collapses_case_and_spaces():
    assert canonicalize_label("  Bad   BACK ") == "bad back"
    assert canonicalize_label("Good") == "good"
    assert canonicalize_label("bad heel") == "bad heel"


def test_canonicalize_label_rejects_empty_values():
    with pytest.raises(ValueError):
        canonicalize_label("   ")
    with pytest.raises(ValueError):
        canonicalize_label(None)  # type: ignore[arg-type]


def test_classes_are_only_the_observed_labels_sorted():
    samples = [
        make_sample(0, label="Good"),
        make_sample(1, label="Bad Back"),
        make_sample(2, label="Bad back"),
        make_sample(3, label="Bad Heel"),
    ]
    assert derive_classes(samples) == ["bad back", "bad heel", "good"]


def test_class_mapping_is_deterministic_and_rejects_duplicates():
    assert class_mapping(["bad back", "good"]) == {"bad back": 0, "good": 1}
    with pytest.raises(DatasetValidationError):
        class_mapping(["good", "good"])


def test_build_sample_preserves_original_label_and_canonical_key():
    sample = make_sample(0, label="Bad BACK", split="train")
    assert sample["label_original"] == "Bad BACK"
    assert sample["label"] == "bad back"


def test_non_canonical_label_field_is_flagged():
    sample = make_sample(0, label="good", split="train")
    sample["label"] = "Good"
    issues = validate_samples([sample], classes=["good"])
    assert any("canonicalizada" in issue for issue in issues)


def test_arbitrary_source_label_is_not_remapped_or_invented():
    # Si el dataset de origen usa otra palabra, se conserva como clase derivada;
    # no se traduce a "good/bad" ni se descarta en silencio.
    sample = make_sample(0, label="Excellent", split="train")
    assert sample["label"] == "excellent"
    assert derive_classes([sample]) == ["excellent"]
