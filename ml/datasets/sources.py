"""Lectura de la estructura de los datasets publicos soportados.

No descarga nada. Solo recorre directorios ya extraidos por el usuario.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, List, Optional, Sequence

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv")
PARTICIPANT_PATTERN = re.compile(r"(?:subject|participant|person)[_-]?(\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class ImageItem:
    path: Path
    relative_path: str
    label_original: str
    source_split: Optional[str]
    participant_id: Optional[str]


@dataclass(frozen=True)
class VideoItem:
    path: Path
    relative_path: str
    label_original: str
    participant_id: str
    exercise: str
    view: Optional[str]


class DatasetLayoutError(ValueError):
    pass


def _sorted_files(root: Path, extensions: Sequence[str]) -> List[Path]:
    allowed = tuple(extension.casefold() for extension in extensions)
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.casefold() in allowed
    )


def _participant_from_path(relative: Path) -> Optional[str]:
    for part in relative.parts:
        match = PARTICIPANT_PATTERN.search(part)
        if match:
            return f"subject_{int(match.group(1)):03d}"
    return None


def iter_zenodo_images(root: str | Path) -> Iterator[ImageItem]:
    """Recorre el Squat Dataset de Zenodo.

    Estructura observada (verificada en metadatos, sin descargar el ZIP):

        train/Good/*.jpg
        train/Bad back/*.jpg
        train/Bad heel/*.jpg
        test/Good/*.jpg
        test/Bad Back/*.jpg
        test/Bad Heel/*.jpg

    La etiqueta es el nombre exacto de la carpeta (se conserva en
    ``label_original``). El split oficial se conserva en ``source_split``.
    El dataset no publica IDs de participante: ``participant_id`` es None.
    """

    base = Path(root)
    if not base.is_dir():
        raise DatasetLayoutError(f"No existe el directorio {base}.")

    found = 0
    for path in _sorted_files(base, IMAGE_EXTENSIONS):
        relative = path.relative_to(base)
        parts = relative.parts
        split_index = next(
            (
                index
                for index, part in enumerate(parts[:-2])
                if part.casefold() in ("train", "test", "val", "validation")
            ),
            None,
        )
        if split_index is None or len(parts) < split_index + 3:
            continue
        split = parts[split_index].casefold()
        source_split = "validation" if split in ("val", "validation") else split
        label = parts[split_index + 1]
        found += 1
        yield ImageItem(
            path=path,
            relative_path=relative.as_posix(),
            label_original=label,
            source_split=source_split,
            participant_id=_participant_from_path(relative),
        )

    if found == 0:
        raise DatasetLayoutError(
            f"No se encontraron imagenes con estructura <split>/<etiqueta>/*.jpg en {base}. "
            "Extrae Dataset.zip y apunta --root a la carpeta que contiene train/ y test/."
        )


def iter_mendeley_videos(
    root: str | Path, *, exercise: str = "squat"
) -> Iterator[VideoItem]:
    """Recorre la organizacion Subject-wise del dataset de Mendeley.

    Estructura del README oficial:

        Dataset Subject-wise/
            subject_001/
                squat/
                    good/
                        front/*.mp4
                        side/*.mp4
                        diagonal/*.mp4
                    bad/
                        ...

    Se conserva solo el ejercicio indicado (por defecto ``squat``). La etiqueta
    original es la carpeta de calidad (``good``/``bad``). El participante se
    extrae de ``subject_NNN`` y se usa como grupo para evitar fuga entre splits.
    """

    base = Path(root)
    if not base.is_dir():
        raise DatasetLayoutError(f"No existe el directorio {base}.")

    target_exercise = exercise.casefold()
    found = 0
    for path in _sorted_files(base, VIDEO_EXTENSIONS):
        relative = path.relative_to(base)
        parts = list(relative.parts)
        exercise_index = next(
            (
                index
                for index, part in enumerate(parts[:-1])
                if part.casefold() == target_exercise
            ),
            None,
        )
        if exercise_index is None:
            continue
        if exercise_index + 1 >= len(parts) - 1:
            continue

        participant_id = _participant_from_path(relative)
        if participant_id is None:
            continue

        label = parts[exercise_index + 1]
        view = (
            parts[exercise_index + 2]
            if exercise_index + 2 <= len(parts) - 2
            else None
        )
        found += 1
        yield VideoItem(
            path=path,
            relative_path=relative.as_posix(),
            label_original=label,
            participant_id=participant_id,
            exercise=parts[exercise_index],
            view=view,
        )

    if found == 0:
        raise DatasetLayoutError(
            f"No se encontraron videos de '{exercise}' con estructura "
            "subject_XXX/<ejercicio>/<calidad>/<vista>/*.mp4 en "
            f"{base}. Usa la organizacion Subject-wise."
        )
