"""Construye el dataset intermedio de ML desde un dataset publico ya extraido.

Uso desde la raiz del repositorio:

    python -m ml.datasets.build_dataset --dataset zenodo --root "C:/datos/Dataset" --output ml/artifacts/zenodo

    python -m ml.datasets.build_dataset --dataset mendeley --root "C:/datos/Dataset Subject-wise" --output ml/artifacts/mendeley

No descarga datos. Requiere mediapipe (y opencv para video) instalados.

Nunca rellena landmarks ausentes: cada muestra rechazada se guarda con su motivo
en ``rejected.json``. El split se asigna con ``preprocessing.splits`` y se
documenta si existe riesgo de fuga.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

from ..preprocessing.export import LandmarkValidationError, build_sample
from ..preprocessing.landmarks import landmarks_from_mediapipe_result
from ..preprocessing.mediapipe_extractor import (
    PoseExtractor,
    read_video_frames,
    resolve_default_model_path,
)
from ..preprocessing.splits import apply_assignments, assign_splits
from .schema import (
    build_manifest,
    class_mapping,
    derive_classes,
    ensure_valid_samples,
    split_counts,
    label_counts,
    write_manifest,
    write_samples_csv,
    write_samples_json,
)
from .sources import (
    DatasetLayoutError,
    iter_mendeley_videos,
    iter_zenodo_images,
)

SOURCE_IDS = {
    "zenodo": "zenodo-17558630",
    "mendeley": "mendeley-kgbb3yn47p-v3",
}


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _reject(
    *,
    source_id: str,
    source_path: str,
    label_original: str,
    reason: str,
    issues: Sequence[str] = (),
    error: Exception | None = None,
) -> Dict[str, Any]:
    return {
        "source_id": source_id,
        "source_path": source_path,
        "label_original": label_original,
        "reason": reason,
        "issues": list(issues),
        "error": None if error is None else f"{type(error).__name__}: {error}",
    }


def _build_from_zenodo(args: argparse.Namespace) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    root = Path(args.root).resolve()
    source_id = SOURCE_IDS["zenodo"]
    items = list(iter_zenodo_images(root))
    if args.limit:
        items = items[: args.limit]

    samples: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    with PoseExtractor(
        args.model,
        running_mode="IMAGE",
        delegate=args.delegate,
        min_detection_confidence=args.min_detection_confidence,
    ) as extractor:
        for item in items:
            relative = _relative(item.path, root)
            try:
                result = extractor.image(item.path)
                landmarks = landmarks_from_mediapipe_result(result)
                if landmarks is None:
                    rejected.append(
                        _reject(
                            source_id=source_id,
                            source_path=relative,
                            label_original=item.label_original,
                            reason="no_person_detected",
                        )
                    )
                    continue
                sample = build_sample(
                    landmarks=landmarks,
                    label=item.label_original,
                    source_id=source_id,
                    participant_id=item.participant_id,
                    source_path=relative,
                    source_split=item.source_split,
                    min_visibility=args.min_visibility,
                )
                samples.append(sample)
            except LandmarkValidationError as error:
                rejected.append(
                    _reject(
                        source_id=source_id,
                        source_path=relative,
                        label_original=item.label_original,
                        reason="invalid_landmarks",
                        issues=error.report.issues,
                        error=error,
                    )
                )
            except Exception as error:  # noqa: BLE001 - se registra y continua
                rejected.append(
                    _reject(
                        source_id=source_id,
                        source_path=relative,
                        label_original=item.label_original,
                        reason="extraction_error",
                        error=error,
                    )
                )

    config = {
        "dataset": "zenodo_squat",
        "root": str(root),
        "model": str(Path(args.model).resolve()) if args.model else str(resolve_default_model_path()),
        "min_visibility": args.min_visibility,
        "items_seen": len(items),
        "samples": len(samples),
        "rejected": len(rejected),
    }
    return samples, rejected, config


def _build_from_mendeley(args: argparse.Namespace) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    root = Path(args.root).resolve()
    source_id = SOURCE_IDS["mendeley"]
    items = list(iter_mendeley_videos(root, exercise=args.exercise))
    if args.limit:
        items = items[: args.limit]

    samples: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    for item in items:
        relative = _relative(item.path, root)
        try:
            frames = read_video_frames(
                item.path,
                stride=args.stride,
                max_frames=args.max_frames_per_video,
            )
        except Exception as error:  # noqa: BLE001
            rejected.append(
                _reject(
                    source_id=source_id,
                    source_path=relative,
                    label_original=item.label_original,
                    reason="video_read_error",
                    error=error,
                )
            )
            continue

        if not frames:
            rejected.append(
                _reject(
                    source_id=source_id,
                    source_path=relative,
                    label_original=item.label_original,
                    reason="no_frames_read",
                )
            )
            continue

        try:
            with PoseExtractor(
                args.model,
                running_mode="VIDEO",
                delegate=args.delegate,
                min_detection_confidence=args.min_detection_confidence,
                min_tracking_confidence=args.min_tracking_confidence,
            ) as extractor:
                for frame in frames:
                    try:
                        result = extractor.video_frame(
                            frame["frame_bgr"], frame["timestamp_ms"]
                        )
                        landmarks = landmarks_from_mediapipe_result(result)
                        if landmarks is None:
                            rejected.append(
                                _reject(
                                    source_id=source_id,
                                    source_path=relative,
                                    label_original=item.label_original,
                                    reason="no_person_detected",
                                    issues=(f"frame_index={frame['frame_index']}",),
                                )
                            )
                            continue
                        sample = build_sample(
                            landmarks=landmarks,
                            label=item.label_original,
                            source_id=source_id,
                            participant_id=item.participant_id,
                            group_id=item.participant_id,
                            source_path=relative,
                            min_visibility=args.min_visibility,
                            occurrence=int(frame["frame_index"]),
                        )
                        sample["exercise"] = item.exercise.casefold()
                        sample["view"] = item.view
                        samples.append(sample)
                    except LandmarkValidationError as error:
                        rejected.append(
                            _reject(
                                source_id=source_id,
                                source_path=relative,
                                label_original=item.label_original,
                                reason="invalid_landmarks",
                                issues=(
                                    f"frame_index={frame['frame_index']}",
                                    *error.report.issues,
                                ),
                                error=error,
                            )
                        )
                    except Exception as error:  # noqa: BLE001
                        rejected.append(
                            _reject(
                                source_id=source_id,
                                source_path=relative,
                                label_original=item.label_original,
                                reason="extraction_error",
                                issues=(f"frame_index={frame['frame_index']}",),
                                error=error,
                            )
                        )
        except Exception as error:  # noqa: BLE001 - fallo al crear el landmarker
            rejected.append(
                _reject(
                    source_id=source_id,
                    source_path=relative,
                    label_original=item.label_original,
                    reason="landmarker_error",
                    error=error,
                )
            )

    config = {
        "dataset": "mendeley_multiview",
        "root": str(root),
        "exercise": args.exercise,
        "model": str(Path(args.model).resolve()) if args.model else str(resolve_default_model_path()),
        "stride": args.stride,
        "max_frames_per_video": args.max_frames_per_video,
        "min_visibility": args.min_visibility,
        "items_seen": len(items),
        "samples": len(samples),
        "rejected": len(rejected),
    }
    return samples, rejected, config


def _write_json(payload: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extrae landmarks y genera el dataset intermedio de Smart Fitness IA."
    )
    parser.add_argument("--dataset", choices=("zenodo", "mendeley"), required=True)
    parser.add_argument("--root", required=True, help="Carpeta del dataset ya extraido.")
    parser.add_argument(
        "--output",
        default=None,
        help="Carpeta de salida (por defecto ml/artifacts/<dataset>).",
    )
    parser.add_argument("--model", default=None, help="Ruta al .task de Pose Landmarker.")
    parser.add_argument("--delegate", default="CPU", choices=("CPU", "GPU"))
    parser.add_argument("--min-visibility", type=float, default=0.5)
    parser.add_argument("--min-detection-confidence", type=float, default=0.5)
    parser.add_argument("--min-tracking-confidence", type=float, default=0.5)
    parser.add_argument("--exercise", default="squat", help="Ejercicio de Mendeley.")
    parser.add_argument("--stride", type=int, default=15, help="Mendeley: 1 de cada N frames.")
    parser.add_argument("--max-frames-per-video", type=int, default=40)
    parser.add_argument("--limit", type=int, default=0, help="Limita imagenes/videos (smoke test).")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-ratio", type=float, default=0.70)
    parser.add_argument("--val-ratio", type=float, default=0.15)
    parser.add_argument("--test-ratio", type=float, default=0.15)
    parser.add_argument("--no-stratify", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.output:
        output_dir = Path(args.output).resolve()
    else:
        output_dir = Path(__file__).resolve().parents[1] / "artifacts" / args.dataset

    try:
        if args.dataset == "zenodo":
            samples, rejected, config = _build_from_zenodo(args)
        else:
            samples, rejected, config = _build_from_mendeley(args)
    except DatasetLayoutError as error:
        print(f"ERROR de estructura: {error}", file=sys.stderr)
        return 2

    if not samples:
        print(
            "ERROR: no se genero ninguna muestra valida. Revisa rejected.json y el modelo.",
            file=sys.stderr,
        )
        _write_json(rejected, output_dir / "rejected.json")
        return 3

    split_result = assign_splits(
        samples,
        train_ratio=args.train_ratio,
        val_ratio=args.val_ratio,
        test_ratio=args.test_ratio,
        seed=args.seed,
        stratify=not args.no_stratify,
        keep_source_split=True,
    )
    samples = apply_assignments(samples, split_result)
    classes = derive_classes(samples)
    ensure_valid_samples(samples, classes=classes, require_split=True)

    write_samples_csv(samples, output_dir / "dataset.csv")
    write_samples_json(samples, output_dir / "dataset.json")
    _write_json(classes, output_dir / "classes.json")
    _write_json(class_mapping(classes), output_dir / "class_mapping.json")
    _write_json(split_result.to_dict(), output_dir / "splits.json")
    _write_json(rejected, output_dir / "rejected.json")

    manifest = build_manifest(
        samples,
        classes=classes,
        split_info=split_result.to_dict(),
        extra={"extraction": config},
    )
    write_manifest(manifest, output_dir / "manifest.json")

    print(f"Dataset escrito en {output_dir}")
    print(f"Muestras: {len(samples)} | rechazadas: {len(rejected)}")
    print(f"Etiquetas: {label_counts(samples)}")
    print(f"Splits: {split_counts(samples)}")
    print(f"Agrupado por participante: {split_result.grouped}")
    for limitation in split_result.limitations:
        print(f"LIMITACION: {limitation}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
