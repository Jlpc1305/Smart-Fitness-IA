"""Pruebas de separacion train/validation/test y prevencion de fuga."""

from __future__ import annotations

import pytest

from ml.preprocessing.splits import (
    apply_assignments,
    assign_splits,
    group_leakage,
)
from _helpers import make_plain_sample


def _grouped(count_participants: int = 10, per_participant: int = 5):
    samples = []
    index = 0
    labels = ("good", "bad")
    for participant in range(count_participants):
        for offset in range(per_participant):
            samples.append(
                make_plain_sample(
                    index,
                    label=labels[offset % len(labels)],
                    group_id=f"subject_{participant:03d}",
                )
            )
            index += 1
    return samples


def _ungrouped(count: int = 60):
    return [
        make_plain_sample(index, label=("good" if index % 2 == 0 else "bad"))
        for index in range(count)
    ]


def test_grouped_split_keeps_participants_isolated_and_is_deterministic():
    samples = _grouped()
    first = assign_splits(samples, seed=123, train_ratio=0.6, val_ratio=0.2, test_ratio=0.2)
    second = assign_splits(samples, seed=123, train_ratio=0.6, val_ratio=0.2, test_ratio=0.2)

    assert first.grouped is True
    assert first.group_field == "group_id"
    assert first.assignments == second.assignments
    assert set(first.assignments) == {sample["sample_id"] for sample in samples}
    assert group_leakage(apply_assignments(samples, first)) == {}

    counts = {split: 0 for split in ("train", "validation", "test")}
    for split in first.assignments.values():
        counts[split] += 1
    assert all(count > 0 for count in counts.values())
    assert counts["train"] >= counts["validation"]
    assert counts["train"] >= counts["test"]


def test_ungrouped_split_documents_leakage_risk_and_is_stratified():
    samples = _ungrouped()
    result = assign_splits(samples, seed=7, train_ratio=0.7, val_ratio=0.15, test_ratio=0.15)
    assert result.grouped is False
    assert result.stratified is True
    assert any("No hay group_id" in limitation for limitation in result.limitations)
    assert any("fuga" in limitation or "filtrar" in limitation for limitation in result.limitations)

    counts = {split: 0 for split in ("train", "validation", "test")}
    for split in result.assignments.values():
        counts[split] += 1
    assert all(count > 0 for count in counts.values())
    assert sum(counts.values()) == 60
    # El reparto por mayor resto puede desviarse como maximo una muestra por
    # clase y split; se comprueba el orden de magnitud, no un valor fragil.
    assert 36 <= counts["train"] <= 45
    assert 6 <= counts["validation"] <= 12
    assert 6 <= counts["test"] <= 12


def test_source_split_test_is_respected():
    samples = []
    for index in range(40):
        source_split = "test" if index >= 30 else "train"
        samples.append(
            make_plain_sample(index, label="good", group_id=None, source_split=source_split)
        )
    result = assign_splits(samples, seed=5)
    for index in range(30, 40):
        assert result.assignments[f"sample-{index:04d}"] == "test"
    assert result.fixed_from_source == 10
    assert any("source_split" in limitation for limitation in result.limitations)


def test_all_samples_with_fixed_source_split_do_not_silently_create_train():
    samples = [
        make_plain_sample(index, label="good", source_split="test") for index in range(5)
    ]
    result = assign_splits(samples)
    assert set(result.assignments.values()) == {"test"}
    assert any("no se pudo crear" in limitation for limitation in result.limitations)


def test_group_leakage_detection():
    samples = [
        make_plain_sample(0, label="good", group_id="subject_001", split="train"),
        make_plain_sample(1, label="bad", group_id="subject_001", split="test"),
        make_plain_sample(2, label="good", group_id="subject_002", split="train"),
    ]
    leakage = group_leakage(samples)
    assert leakage == {"subject_001": ["test", "train"]}


def test_apply_assignments_does_not_mutate_input():
    samples = _ungrouped(10)
    result = assign_splits(samples, seed=1)
    updated = apply_assignments(samples, result)
    assert all(sample.get("split") is None for sample in samples)
    assert all(copy.get("split") is not None for copy in updated)


def test_invalid_ratios_are_rejected():
    samples = _ungrouped(10)
    with pytest.raises(ValueError, match="sumar 1.0"):
        assign_splits(samples, train_ratio=0.5, val_ratio=0.2, test_ratio=0.2)
    with pytest.raises(ValueError, match="negativas"):
        assign_splits(samples, train_ratio=1.1, val_ratio=-0.1, test_ratio=0.0)


def test_duplicate_sample_ids_are_rejected():
    samples = _ungrouped(2)
    samples[1]["sample_id"] = samples[0]["sample_id"]
    with pytest.raises(ValueError, match="duplicados"):
        assign_splits(samples)


@pytest.mark.parametrize("participants", [2, 3])
def test_filling_empty_splits_preserves_whole_groups(participants):
    samples = _grouped(count_participants=participants)
    result = assign_splits(samples)
    assert len(set(result.assignments.values())) == participants
    assert group_leakage(apply_assignments(samples, result)) == {}
