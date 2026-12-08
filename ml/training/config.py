"""Carga y validacion de configuracion de entrenamiento."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any, Dict, Mapping, MutableMapping

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_CONFIG: Dict[str, Any] = {
    "experiment": {"name": "squat-pose-v1", "seed": 42},
    "dataset": {
        "path": "ml/artifacts/dataset.csv",
        "manifest": "ml/artifacts/manifest.json",
        "classes": "ml/artifacts/classes.json",
    },
    "split": {
        "train": 0.70,
        "validation": 0.15,
        "test": 0.15,
        "keep_source_split": True,
        "stratify": True,
    },
    "models": {"random_forest": True, "mlp": True},
    "random_forest": {
        "n_estimators": 300,
        "max_depth": None,
        "min_samples_leaf": 2,
        "min_samples_split": 2,
        "max_features": "sqrt",
        "class_weight": "balanced",
        "n_jobs": -1,
    },
    "mlp": {
        "hidden_dims": [128, 64],
        "dropout": 0.2,
        "epochs": 80,
        "batch_size": 64,
        "learning_rate": 0.001,
        "weight_decay": 0.0001,
        "patience": 10,
        "class_weight": "balanced",
        "device": "auto",
    },
    "output": {
        "dir": "ml/artifacts/run_v1",
        "save_plots": True,
        "export_onnx": False,
    },
}


class ConfigError(ValueError):
    pass


def _deep_merge(base: MutableMapping[str, Any], override: Mapping[str, Any]) -> MutableMapping[str, Any]:
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(base.get(key), MutableMapping):
            _deep_merge(base[key], value)  # type: ignore[arg-type]
        else:
            base[key] = value
    return base


def load_config(path: str | Path) -> Dict[str, Any]:
    try:
        import yaml  # type: ignore
    except ImportError as error:  # pragma: no cover
        raise ConfigError(
            "PyYAML no esta instalado. Instala ml/requirements.txt o usa un JSON."
        ) from error

    config_path = Path(path)
    if not config_path.is_file():
        raise ConfigError(f"No existe el archivo de configuracion {config_path}.")
    with config_path.open("r", encoding="utf-8") as handle:
        if config_path.suffix.casefold() == ".json":
            payload = json.load(handle)
        else:
            payload = yaml.safe_load(handle) or {}
    if not isinstance(payload, Mapping):
        raise ConfigError("La configuracion debe ser un objeto.")
    merged = _deep_merge(json.loads(json.dumps(DEFAULT_CONFIG)), payload)
    validate_config(merged)
    merged["_config_path"] = str(config_path)
    merged["_config_hash"] = config_hash(merged)
    return dict(merged)


def config_hash(config: Mapping[str, Any]) -> str:
    payload = {key: value for key, value in config.items() if not key.startswith("_")}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_config(config: Mapping[str, Any]) -> None:
    issues = []
    split = config.get("split") or {}
    ratios = [float(split.get("train", 0)), float(split.get("validation", 0)), float(split.get("test", 0))]
    if any(value < 0 for value in ratios):
        issues.append("Las proporciones de split no pueden ser negativas.")
    if abs(sum(ratios) - 1.0) > 1e-6:
        issues.append(f"Las proporciones de split deben sumar 1.0; suman {sum(ratios)}.")

    mlp = config.get("mlp") or {}
    if int(mlp.get("epochs", 0)) <= 0:
        issues.append("mlp.epochs debe ser > 0.")
    if int(mlp.get("batch_size", 0)) <= 0:
        issues.append("mlp.batch_size debe ser > 0.")
    if float(mlp.get("learning_rate", 0)) <= 0:
        issues.append("mlp.learning_rate debe ser > 0.")
    hidden = mlp.get("hidden_dims", [])
    if not isinstance(hidden, list) or not hidden or any(int(width) <= 0 for width in hidden):
        issues.append("mlp.hidden_dims debe ser una lista no vacia de enteros positivos.")

    rf = config.get("random_forest") or {}
    if int(rf.get("n_estimators", 0)) <= 0:
        issues.append("random_forest.n_estimators debe ser > 0.")

    if issues:
        raise ConfigError(" ".join(issues))


def resolve_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def set_global_seed(seed: int) -> None:
    random.seed(seed)
    try:
        import numpy as np  # type: ignore

        np.random.seed(seed)
    except ImportError:
        pass
    try:
        import torch  # type: ignore

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass
