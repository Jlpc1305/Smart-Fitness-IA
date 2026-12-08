"""Separacion train/validation/test con agrupacion y prevencion de fuga.

Reglas:

- Si existe ``group_id`` (persona, video o sesion) en todas las muestras, se
  separa por grupo: ningun grupo aparece en mas de un split. Es la opcion segura
  para el dataset de Mendeley, que identifica sujetos.
- Si no existe, se separa por muestra con estratificacion por etiqueta y se
  registra la limitacion: frames de la misma persona pueden quedar en train y
  test. Es el caso del dataset de Zenodo, que no publica IDs de participante.
- Si las muestras ya traen ``source_split`` (train/test oficial), se respeta:
  ``test`` va a test y el pool ``train`` se divide en train/validation.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SPLITS: Tuple[str, str, str] = ("train", "validation", "test")
SPLIT_ALIASES: Dict[str, str] = {
    "train": "train",
    "training": "train",
    "val": "validation",
    "valid": "validation",
    "validation": "validation",
    "test": "test",
    "testing": "test",
}


@dataclass(frozen=True)
class SplitResult:
    assignments: Dict[str, str]
    grouped: bool
    group_field: Optional[str]
    stratified: bool
    ratios: Dict[str, float]
    limitations: Tuple[str, ...]
    fixed_from_source: int

    def to_dict(self) -> Dict[str, Any]:
        counts: Dict[str, int] = {split: 0 for split in SPLITS}
        for split in self.assignments.values():
            counts[split] = counts.get(split, 0) + 1
        return {
            "assignments": dict(self.assignments),
            "grouped": self.grouped,
            "group_field": self.group_field,
            "stratified": self.stratified,
            "ratios": dict(self.ratios),
            "counts": counts,
            "fixed_from_source": self.fixed_from_source,
            "limitations": list(self.limitations),
        }


def _normalize_ratios(
    train_ratio: float, val_ratio: float, test_ratio: float
) -> Dict[str, float]:
    ratios = {
        "train": float(train_ratio),
        "validation": float(val_ratio),
        "test": float(test_ratio),
    }
    if any(value < 0 for value in ratios.values()):
        raise ValueError("Las proporciones de split no pueden ser negativas.")
    total = sum(ratios.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"Las proporciones deben sumar 1.0; suman {total}.")
    return ratios


def _source_split_value(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    return SPLIT_ALIASES.get(value.strip().casefold())


def _split_counts(n: int, ratios: Mapping[str, float]) -> Dict[str, int]:
    """Reparte ``n`` elementos por proporcion con el metodo del mayor resto."""

    if n <= 0:
        return {split: 0 for split in SPLITS}
    raw = {split: n * ratios[split] for split in SPLITS}
    counts = {split: int(math.floor(raw[split])) for split in SPLITS}
    remainder = n - sum(counts.values())
    order = sorted(SPLITS, key=lambda split: raw[split] - counts[split], reverse=True)
    for split in order[:remainder]:
        counts[split] += 1
    return counts


def _assign_stratified(
    indices_by_label: Mapping[str, Sequence[int]],
    ratios: Mapping[str, float],
    rng: random.Random,
) -> Dict[int, str]:
    assignment: Dict[int, str] = {}
    for label in sorted(indices_by_label):
        indices = list(indices_by_label[label])
        rng.shuffle(indices)
        counts = _split_counts(len(indices), ratios)
        cursor = 0
        for split in SPLITS:
            for index in indices[cursor:cursor + counts[split]]:
                assignment[index] = split
            cursor += counts[split]
    return assignment


def _assign_groups(
    groups: Mapping[str, Sequence[int]],
    ratios: Mapping[str, float],
    rng: random.Random,
) -> Dict[int, str]:
    keys = list(groups.keys())
    rng.shuffle(keys)
    # Los grupos grandes primero reducen el desequilibrio final; el shuffle previo
    # desempata de forma determinista.
    keys.sort(key=lambda key: -len(groups[key]))

    active = [split for split in SPLITS if ratios[split] > 0]
    total = sum(len(groups[key]) for key in keys)
    targets = {split: total * ratios[split] for split in SPLITS}
    current = {split: 0 for split in SPLITS}
    group_split: Dict[str, str] = {}

    for index, key in enumerate(keys):
        empty = [split for split in active if current[split] == 0]
        remaining = len(keys) - index
        candidates = empty if remaining <= len(empty) else active
        split = max(candidates, key=lambda candidate: targets[candidate] - current[candidate])
        group_split[key] = split
        current[split] += len(groups[key])

    assignment: Dict[int, str] = {}
    for key, split in group_split.items():
        for index in groups[key]:
            assignment[index] = split
    return assignment


def _ensure_non_empty(
    assignment: Dict[int, str],
    total: int,
    ratios: Mapping[str, float],
) -> None:
    """Evita splits vacios cuando hay suficientes muestras y proporcion > 0."""

    active = [split for split in SPLITS if ratios[split] > 0]
    if total < len(active):
        return
    for split in active:
        if any(value == split for value in assignment.values()):
            continue
        donor_split = max(
            active,
            key=lambda candidate: sum(1 for value in assignment.values() if value == candidate),
        )
        donors = [index for index, value in assignment.items() if value == donor_split]
        if not donors:
            continue
        assignment[donors[-1]] = split


def assign_splits(
    samples: Sequence[Mapping[str, Any]],
    *,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
    group_field: str = "group_id",
    stratify: bool = True,
    keep_source_split: bool = True,
) -> SplitResult:
    """Asigna un split a cada muestra y devuelve el resultado y sus limitaciones."""

    ratios = _normalize_ratios(train_ratio, val_ratio, test_ratio)
    if not samples:
        raise ValueError("No hay muestras para separar.")

    sample_ids = [str(sample.get("sample_id")) for sample in samples]
    if len(set(sample_ids)) != len(sample_ids):
        raise ValueError("Hay sample_id duplicados; no se puede separar sin ambiguedad.")

    rng = random.Random(seed)
    limitations: List[str] = []

    groups_available = all(
        isinstance(sample.get(group_field), str) and str(sample.get(group_field)).strip()
        for sample in samples
    )
    unique_groups = (
        len({str(sample[group_field]) for sample in samples}) if groups_available else 0
    )
    grouped = groups_available and unique_groups > 1

    if groups_available and unique_groups == 1:
        limitations.append(
            f"Todas las muestras comparten {group_field}={samples[0][group_field]!r}; "
            "no es posible separar por grupo y se usa separacion por muestra."
        )

    # Split oficial del dataset (por ejemplo Zenodo train/test).
    fixed: Dict[int, str] = {}
    pool: List[int] = []
    if keep_source_split:
        for index, sample in enumerate(samples):
            source_split = _source_split_value(sample.get("source_split"))
            if source_split in ("test", "validation"):
                fixed[index] = source_split
            else:
                pool.append(index)
    else:
        pool = list(range(len(samples)))

    fixed_count = len(fixed)
    if fixed_count:
        limitations.append(
            "Se respeto source_split de origen (test/validation); el pool train se "
            "dividio en train/validation. Si el split original fue aleatorio por "
            "frame, pueden existir frames de la misma persona en train y test."
        )

    if fixed_count == len(samples):
        limitations.append(
            "Todas las muestras venian con split de origen; no se pudo crear un "
            "conjunto de entrenamiento nuevo."
        )
        assignments = {
            sample_ids[index]: split for index, split in fixed.items()
        }
        return SplitResult(
            assignments=assignments,
            grouped=grouped,
            group_field=group_field if grouped else None,
            stratified=False,
            ratios=ratios,
            limitations=tuple(limitations),
            fixed_from_source=fixed_count,
        )

    # Si solo queda el pool train, la proporcion de validation se recalcula sobre
    # el pool para no perder el objetivo global.
    pool_ratios = dict(ratios)
    if fixed_count:
        pool_ratios["test"] = 0.0
        remaining = ratios["train"] + ratios["validation"]
        pool_ratios["train"] = (
            ratios["train"] / remaining if remaining > 0 else 1.0
        )
        pool_ratios["validation"] = (
            ratios["validation"] / remaining if remaining > 0 else 0.0
        )

    if grouped:
        groups: Dict[str, List[int]] = {}
        for index in pool:
            groups.setdefault(str(samples[index][group_field]), []).append(index)
        pool_assignment = _assign_groups(groups, pool_ratios, rng)
        stratified = False
        limitations.append(
            f"Separacion por {group_field}: ningun grupo aparece en mas de un split. "
            "No se estratifica por etiqueta porque se prioriza no filtrar la misma "
            "persona/sesion."
        )
    else:
        indices_by_label: Dict[str, List[int]] = {}
        for index in pool:
            label = str(samples[index].get("label", ""))
            indices_by_label.setdefault(label, []).append(index)
        pool_assignment = (
            _assign_stratified(indices_by_label, pool_ratios, rng)
            if stratify
            else {
                index: split
                for index, split in zip(
                    sorted(pool),
                    [
                        split
                        for split in SPLITS
                        for _ in range(
                            _split_counts(len(pool), pool_ratios)[split]
                        )
                    ],
                )
            }
        )
        stratified = bool(stratify)
        if not grouped:
            limitations.append(
                "No hay group_id/participant_id para todas las muestras; la "
                "separacion es por muestra y puede filtrar frames de la misma "
                "persona o sesion entre train y test. No usar estas metricas como "
                "validacion independiente de generalizacion."
            )

    if not grouped:
        _ensure_non_empty(pool_assignment, len(pool), pool_ratios)
    elif len(groups) < sum(ratio > 0 for ratio in pool_ratios.values()):
        limitations.append("Hay menos grupos disponibles que splits activos en el pool.")

    assignments: Dict[str, str] = {
        sample_ids[index]: split for index, split in fixed.items()
    }
    for index, split in pool_assignment.items():
        assignments[sample_ids[index]] = split

    return SplitResult(
        assignments=assignments,
        grouped=grouped,
        group_field=group_field if grouped else None,
        stratified=stratified,
        ratios=ratios,
        limitations=tuple(limitations),
        fixed_from_source=fixed_count,
    )


def group_leakage(
    samples: Sequence[Mapping[str, Any]], *, group_field: str = "group_id"
) -> Dict[str, List[str]]:
    """Devuelve los grupos que aparecen en mas de un split.

    Un diccionario vacio significa que no se detecto fuga por grupo. Si no hay
    ``group_field`` no se puede comprobar; el llamador debe registrar la
    limitacion.
    """

    seen: Dict[str, set[str]] = {}
    for sample in samples:
        group = sample.get(group_field)
        split = sample.get("split")
        if isinstance(group, str) and group and split:
            seen.setdefault(group, set()).add(str(split))
    return {
        group: sorted(splits)
        for group, splits in sorted(seen.items())
        if len(splits) > 1
    }


def apply_assignments(
    samples: Sequence[Mapping[str, Any]], result: SplitResult
) -> List[Dict[str, Any]]:
    """Devuelve copias de las muestras con el campo ``split`` aplicado."""

    updated: List[Dict[str, Any]] = []
    for sample in samples:
        sample_id = str(sample.get("sample_id"))
        if sample_id not in result.assignments:
            raise KeyError(f"Falta la asignacion para {sample_id}.")
        copy = dict(sample)
        copy["split"] = result.assignments[sample_id]
        updated.append(copy)
    return updated
