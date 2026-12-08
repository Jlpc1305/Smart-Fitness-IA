"""Entrenamiento reproducible de Random Forest y MLP.

Uso desde la raiz del repositorio:

    python -m ml.training.train --config ml/configs/training_v1.yaml

El script:

1. Carga el CSV intermedio y valida el contrato (99 features finitas).
2. Usa el split existente o lo calcula con agrupacion por participante.
3. Comprueba que ningun grupo aparezca en dos splits (fuga de datos).
4. Entrena Random Forest y/o MLP, evalua en validation y test.
5. Guarda pesos, clases, metadatos, normalizacion, metricas e historial.

No inventa metricas: si falta una dependencia o un split, falla y lo indica.
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..datasets.schema import (
    FEATURE_COLUMNS,
    build_manifest,
    class_mapping,
    derive_classes,
    read_manifest,
    read_samples_csv,
    split_counts,
    label_counts,
    sha256_file,
)
from ..evaluation.metrics import (
    evaluate_predictions,
    plot_confusion_matrix,
    save_confusion_matrix_csv,
    save_metrics,
    summarize,
)
from ..models.mlp_torch import (
    MLPConfig,
    export_onnx,
    save_checkpoint,
    train_mlp,
    write_model_metadata,
)
from ..models.random_forest import (
    save_random_forest,
    train_random_forest,
)
from ..preprocessing.pose_contract import POSE_VECTOR_LENGTH, PREPROCESSING_VERSION
from ..preprocessing.splits import (
    apply_assignments,
    assign_splits,
    group_leakage,
)
from .config import (
    ConfigError,
    config_hash,
    load_config,
    resolve_path,
    set_global_seed,
)

NORMALIZATION_INFO: Dict[str, Any] = {
    "version": PREPROCESSING_VERSION,
    "center": "midpoint(left_hip, right_hip)",
    "scale": "distance_2d(shoulder_midpoint, hip_midpoint)",
    "fallback": "distance_2d(left_hip, right_hip)",
    "use_z_for_scale": False,
    "epsilon": 1e-6,
    "extra_scaler": None,
    "feature_columns": list(FEATURE_COLUMNS),
}


def _package_version(name: str) -> Optional[str]:
    try:
        from importlib import metadata

        return metadata.version(name)
    except Exception:  # noqa: BLE001
        return None


def _environment() -> Dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": _package_version("numpy"),
        "pandas": _package_version("pandas"),
        "scikit-learn": _package_version("scikit-learn"),
        "torch": _package_version("torch"),
    }


def _load_classes(config: Mapping[str, Any], samples: Sequence[Mapping[str, Any]]) -> List[str]:
    classes_path = resolve_path(config["dataset"]["classes"])
    if classes_path.is_file():
        with classes_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, list) or not all(isinstance(item, str) for item in payload):
            raise ConfigError(f"{classes_path} debe contener una lista de clases.")
        classes = list(payload)
    else:
        classes = derive_classes(samples)

    if len(set(classes)) != len(classes):
        raise ConfigError("Hay clases duplicadas.")
    missing = sorted(set(classes) - {str(sample["label"]) for sample in samples})
    present_extra = sorted({str(sample["label"]) for sample in samples} - set(classes))
    if present_extra:
        raise ConfigError(
            f"Hay etiquetas en el dataset que no estan en classes: {present_extra}."
        )
    if missing:
        raise ConfigError(
            f"classes contiene etiquetas sin muestras: {missing}. Revisa el dataset."
        )
    return classes


def _matrix(samples: Sequence[Mapping[str, Any]]) -> List[List[float]]:
    return [[float(value) for value in sample["features"]] for sample in samples]


def _labels(samples: Sequence[Mapping[str, Any]]) -> List[str]:
    return [str(sample["label"]) for sample in samples]


def _ensure_splits(
    samples: Sequence[Mapping[str, Any]], config: Mapping[str, Any]
) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if all(sample.get("split") in ("train", "validation", "test") for sample in samples):
        split_info = {
            "source": "dataset_column",
            "counts": split_counts(samples),
            "limitations": [],
        }
        return [dict(sample) for sample in samples], split_info

    split_config = config.get("split", {})
    result = assign_splits(
        samples,
        train_ratio=float(split_config.get("train", 0.70)),
        val_ratio=float(split_config.get("validation", 0.15)),
        test_ratio=float(split_config.get("test", 0.15)),
        seed=int(config["experiment"]["seed"]),
        stratify=bool(split_config.get("stratify", True)),
        keep_source_split=bool(split_config.get("keep_source_split", True)),
    )
    updated = apply_assignments(samples, result)
    split_info = result.to_dict()
    split_info["source"] = "computed"
    return updated, split_info


def _verify_no_leakage(samples: Sequence[Mapping[str, Any]], split_info: Mapping[str, Any]) -> None:
    leakage = group_leakage(samples)
    if leakage:
        preview = ", ".join(f"{group}->{splits}" for group, splits in list(leakage.items())[:5])
        raise ConfigError(
            "Fuga de datos: hay grupos en mas de un split. "
            f"Ejemplos: {preview}. Regenera el split con agrupacion."
        )
    has_groups = any(sample.get("group_id") for sample in samples)
    if not has_groups:
        split_info.setdefault("limitations", [])
        if isinstance(split_info["limitations"], list):
            split_info["limitations"].append(
                "No se pudo comprobar fuga por grupo: el dataset no tiene group_id."
            )


def _write_history(history: Sequence[Mapping[str, float]], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    keys: List[str] = []
    for record in history:
        for key in record:
            if key not in keys:
                keys.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for record in history:
            writer.writerow(record)
    return path


def _write_importances(importances: Optional[Sequence[float]], path: Path) -> Optional[Path]:
    if importances is None:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["feature", "importance"])
        for column, value in zip(FEATURE_COLUMNS, importances):
            writer.writerow([column, repr(float(value))])
    return path


def _plot_safe(
    matrix: Sequence[Sequence[int]],
    classes: Sequence[str],
    path: Path,
    title: str,
    enabled: bool,
) -> Optional[str]:
    if not enabled:
        return "disabled"
    try:
        plot_confusion_matrix(matrix, classes, path, title=title)
        return str(path)
    except Exception as error:  # noqa: BLE001 - el CSV sigue disponible
        return f"plot_error: {type(error).__name__}: {error}"


def _write_comparison(
    results: Mapping[str, Mapping[str, Any]], path: Path
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["model", "split", "accuracy", "precision_macro", "recall_macro", "f1_macro", "samples"]
        )
        for model_name in sorted(results):
            for split_name in ("validation", "test"):
                metrics = results[model_name].get(split_name)
                if not metrics:
                    continue
                writer.writerow(
                    [
                        model_name,
                        split_name,
                        repr(metrics["accuracy"]),
                        repr(metrics["precision_macro"]),
                        repr(metrics["recall_macro"]),
                        repr(metrics["f1_macro"]),
                        metrics["sample_count"],
                    ]
                )
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Entrena RF y MLP sobre el dataset de pose.")
    parser.add_argument(
        "--config",
        default="ml/configs/training_v1.yaml",
        help="Configuracion YAML/JSON.",
    )
    parser.add_argument("--dataset", default=None, help="CSV de entrada (sobreescribe config).")
    parser.add_argument("--output", default=None, help="Carpeta de salida (sobreescribe config).")
    parser.add_argument(
        "--models",
        choices=("both", "rf", "mlp"),
        default="both",
        help="Modelos a entrenar.",
    )
    parser.add_argument("--device", default=None, help="auto, cpu o cuda para la MLP.")
    parser.add_argument("--export-onnx", action="store_true")
    parser.add_argument("--no-plots", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(resolve_path(args.config))
    except ConfigError as error:
        print(f"ERROR de configuracion: {error}", file=sys.stderr)
        return 2

    dataset_path = resolve_path(args.dataset or config["dataset"]["path"])
    output_dir = resolve_path(args.output or config["output"]["dir"])
    manifest_path = resolve_path(config["dataset"]["manifest"])
    seed = int(config["experiment"]["seed"])
    set_global_seed(seed)

    if not dataset_path.is_file():
        print(
            f"ERROR: no existe el dataset {dataset_path}. Genera uno con "
            "python -m ml.datasets.build_dataset o revisa dataset.path.",
            file=sys.stderr,
        )
        return 3

    try:
        samples = read_samples_csv(dataset_path, require_split=False)
        classes = _load_classes(config, samples)
        samples, split_info = _ensure_splits(samples, config)
        _verify_no_leakage(samples, split_info)

        by_split: Dict[str, List[Dict[str, Any]]] = {
            "train": [], "validation": [], "test": []
        }
        for sample in samples:
            by_split[str(sample["split"])].append(sample)
        if not by_split["train"]:
            raise ConfigError("El split train esta vacio.")
        if not by_split["validation"]:
            raise ConfigError(
                "El split validation esta vacio. La MLP necesita validacion para "
                "early stopping. Regenera el dataset o ajusta el split."
            )
        if not by_split["test"]:
            raise ConfigError("El split test esta vacio.")

        train_labels = _labels(by_split["train"])
        missing_in_train = sorted(set(classes) - set(train_labels))
        if missing_in_train:
            raise ConfigError(
                f"Clases sin muestras en train: {missing_in_train}. Ajusta el split."
            )

        x_train = _matrix(by_split["train"])
        y_train = train_labels
        x_val = _matrix(by_split["validation"])
        y_val = _labels(by_split["validation"])
        x_test = _matrix(by_split["test"])
        y_test = _labels(by_split["test"])

        output_dir.mkdir(parents=True, exist_ok=True)

        dataset_manifest = None
        if manifest_path.is_file():
            try:
                dataset_manifest = read_manifest(manifest_path)
            except Exception:  # noqa: BLE001
                dataset_manifest = None
        if dataset_manifest is None:
            dataset_manifest = build_manifest(samples, classes=classes, split_info=split_info)

        run_metadata: Dict[str, Any] = {
            "status": "running",
            "experiment": config["experiment"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "config_path": config.get("_config_path"),
            "config_hash": config_hash(config),
            "config": {key: value for key, value in config.items() if not key.startswith("_")},
            "seed": seed,
            "dataset": {
                "path": str(dataset_path),
                "sha256": sha256_file(dataset_path),
                "sample_count": len(samples),
                "label_counts": label_counts(samples),
                "split_counts": split_counts(samples),
                "classes": classes,
                "class_mapping": class_mapping(classes),
                "split_info": split_info,
                "manifest_summary": {
                    "sources": dataset_manifest.get("sources"),
                    "participant_count": dataset_manifest.get("participant_count"),
                    "limitations": dataset_manifest.get("limitations"),
                },
            },
            "normalization": NORMALIZATION_INFO,
            "environment": _environment(),
            "models": {},
        }

        results: Dict[str, Dict[str, Any]] = {}
        model_selection = args.models
        run_rf = model_selection in ("both", "rf") and bool(
            config["models"].get("random_forest", True)
        )
        run_mlp = model_selection in ("both", "mlp") and bool(config["models"].get("mlp", True))

        if not run_rf and not run_mlp:
            raise ConfigError("No hay ningun modelo seleccionado para entrenar.")

        if run_rf:
            print("Entrenando Random Forest...")
            rf = train_random_forest(
                x_train,
                y_train,
                classes=classes,
                params=config.get("random_forest"),
                seed=seed,
            )
            rf_val = evaluate_predictions(y_val, rf.predict(x_val), classes)
            rf_test = evaluate_predictions(y_test, rf.predict(x_test), classes)
            results["random_forest"] = {"validation": rf_val, "test": rf_test}

            rf_path = save_random_forest(rf, output_dir / "random_forest.joblib")
            save_metrics(rf_val, output_dir / "metrics_random_forest_validation.json")
            save_metrics(rf_test, output_dir / "metrics_random_forest_test.json")
            save_confusion_matrix_csv(
                rf_test["confusion_matrix"], classes, output_dir / "confusion_random_forest_test.csv"
            )
            rf_plot = _plot_safe(
                rf_test["confusion_matrix"],
                classes,
                output_dir / "confusion_random_forest_test.png",
                "Random Forest - test",
                bool(config["output"].get("save_plots", True)) and not args.no_plots,
            )
            importances_path = _write_importances(
                rf.feature_importances(), output_dir / "feature_importances.csv"
            )
            run_metadata["models"]["random_forest"] = {
                "status": "trained",
                "artifact": str(rf_path),
                "feature_importances": None if importances_path is None else str(importances_path),
                "confusion_plot": rf_plot,
                "validation": summarize(rf_val),
                "test": summarize(rf_test),
            }
            print(f"Random Forest listo: {summarize(rf_test)}")

        if run_mlp:
            print("Entrenando MLP...")
            mlp_config = MLPConfig.from_mapping(config.get("mlp", {}), seed=seed)
            if args.device:
                mlp_config = MLPConfig(**{**mlp_config.to_dict(), "device": args.device})
            trained = train_mlp(
                x_train,
                y_train,
                x_val,
                y_val,
                classes=classes,
                config=mlp_config,
            )
            mlp_val = evaluate_predictions(y_val, trained.predict(x_val), classes)
            mlp_test = evaluate_predictions(y_test, trained.predict(x_test), classes)
            results["mlp"] = {"validation": mlp_val, "test": mlp_test}

            checkpoint = save_checkpoint(
                trained,
                output_dir / "mlp.pt",
                normalization=NORMALIZATION_INFO,
                metrics={"validation": mlp_val, "test": mlp_test},
            )
            metadata_path = write_model_metadata(
                trained,
                output_dir / "mlp_metadata.json",
                normalization=NORMALIZATION_INFO,
                extra={"validation": mlp_val, "test": mlp_test},
            )
            save_metrics(mlp_val, output_dir / "metrics_mlp_validation.json")
            save_metrics(mlp_test, output_dir / "metrics_mlp_test.json")
            save_confusion_matrix_csv(
                mlp_test["confusion_matrix"], classes, output_dir / "confusion_mlp_test.csv"
            )
            mlp_plot = _plot_safe(
                mlp_test["confusion_matrix"],
                classes,
                output_dir / "confusion_mlp_test.png",
                "MLP - test",
                bool(config["output"].get("save_plots", True)) and not args.no_plots,
            )
            history_path = _write_history(trained.history, output_dir / "mlp_history.csv")
            onnx_path = None
            if args.export_onnx or bool(config["output"].get("export_onnx", False)):
                onnx_path = export_onnx(trained, output_dir / "mlp.onnx")

            run_metadata["models"]["mlp"] = {
                "status": "trained",
                "artifact": str(checkpoint),
                "metadata": str(metadata_path),
                "history": str(history_path),
                "onnx": None if onnx_path is None else str(onnx_path),
                "confusion_plot": mlp_plot,
                "best_epoch": trained.best_epoch,
                "best_val_loss": trained.best_val_loss,
                "validation": summarize(mlp_val),
                "test": summarize(mlp_test),
            }
            print(f"MLP lista: {summarize(mlp_test)}")

        for name in results:
            for split_name in ("validation", "test"):
                save_metrics(
                    results[name][split_name],
                    output_dir / f"metrics_{name}_{split_name}.json",
                )
        _write_comparison(results, output_dir / "model_comparison.csv")

        with (output_dir / "classes.json").open("w", encoding="utf-8") as handle:
            json.dump(classes, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        with (output_dir / "class_mapping.json").open("w", encoding="utf-8") as handle:
            json.dump(class_mapping(classes), handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        with (output_dir / "normalization.json").open("w", encoding="utf-8") as handle:
            json.dump(NORMALIZATION_INFO, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        with (output_dir / "metrics.json").open("w", encoding="utf-8") as handle:
            json.dump(results, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        with (output_dir / "split_assignments.json").open("w", encoding="utf-8") as handle:
            json.dump(split_info, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

        run_metadata["status"] = "completed"
        run_metadata["metrics"] = results
        run_metadata["comparison"] = str(output_dir / "model_comparison.csv")
        with (output_dir / "run_metadata.json").open("w", encoding="utf-8") as handle:
            json.dump(run_metadata, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

        print(f"Artefactos en {output_dir}")
        return 0
    except Exception as error:  # noqa: BLE001 - se informa sin fingir exito
        print(f"ERROR: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
