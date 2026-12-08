"""Modelo base Random Forest (scikit-learn) con importacion perezosa."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence


class MLDependencyError(RuntimeError):
    """Falta una dependencia opcional del modulo ML."""


def require_sklearn() -> Any:
    try:
        import sklearn  # noqa: F401  # type: ignore
    except ImportError as error:  # pragma: no cover - depende del entorno
        raise MLDependencyError(
            "scikit-learn no esta instalado. Instala las dependencias del modulo ML "
            "con: python -m pip install -r ml/requirements.txt"
        ) from error
    return sklearn


DEFAULT_RF_PARAMS: Dict[str, Any] = {
    "n_estimators": 300,
    "max_depth": None,
    "min_samples_leaf": 2,
    "min_samples_split": 2,
    "max_features": "sqrt",
    "class_weight": "balanced",
    "n_jobs": -1,
}


def build_random_forest(
    params: Optional[Mapping[str, Any]] = None, *, seed: int = 42
) -> Any:
    """Crea un ``RandomForestClassifier`` reproducible."""

    require_sklearn()
    from sklearn.ensemble import RandomForestClassifier

    merged = dict(DEFAULT_RF_PARAMS)
    if params:
        merged.update({key: value for key, value in params.items() if value is not None})
    merged["random_state"] = int(seed)
    return RandomForestClassifier(**merged)


@dataclass(frozen=True)
class TrainedRandomForest:
    model: Any
    classes: List[str]
    params: Dict[str, Any]
    seed: int

    def predict(self, features: Sequence[Sequence[float]]) -> List[str]:
        indices = self.model.predict(list(features))
        return [self.classes[int(index)] for index in indices]

    def predict_proba(self, features: Sequence[Sequence[float]]) -> List[List[float]]:
        probabilities = self.model.predict_proba(list(features))
        return [list(map(float, row)) for row in probabilities]

    def feature_importances(self) -> Optional[List[float]]:
        importances = getattr(self.model, "feature_importances_", None)
        if importances is None:
            return None
        return [float(value) for value in importances]


def train_random_forest(
    features: Sequence[Sequence[float]],
    labels: Sequence[str],
    *,
    classes: Sequence[str],
    params: Optional[Mapping[str, Any]] = None,
    seed: int = 42,
) -> TrainedRandomForest:
    """Entrena el modelo y conserva el orden de ``classes`` para predecir."""

    if len(features) != len(labels):
        raise ValueError("features y labels deben tener la misma longitud.")
    if not features:
        raise ValueError("No hay muestras para entrenar.")

    class_to_index = {label: index for index, label in enumerate(classes)}
    unknown = sorted({label for label in labels if label not in class_to_index})
    if unknown:
        raise ValueError(f"Etiquetas fuera de classes: {unknown}.")

    targets = [class_to_index[label] for label in labels]
    model = build_random_forest(params, seed=seed)
    model.fit(list(features), targets)
    merged = dict(DEFAULT_RF_PARAMS)
    if params:
        merged.update({key: value for key, value in params.items() if value is not None})
    merged["random_state"] = int(seed)
    return TrainedRandomForest(
        model=model, classes=list(classes), params=merged, seed=int(seed)
    )


def save_random_forest(trained: TrainedRandomForest, path: str | Path) -> Path:
    require_sklearn()
    import joblib

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "format_version": "smartfit-random-forest/1.0",
            "model": trained.model,
            "classes": trained.classes,
            "params": trained.params,
            "seed": trained.seed,
        },
        output,
    )
    return output


def load_random_forest(path: str | Path) -> TrainedRandomForest:
    require_sklearn()
    import joblib

    payload = joblib.load(Path(path))
    return TrainedRandomForest(
        model=payload["model"],
        classes=list(payload["classes"]),
        params=dict(payload.get("params", {})),
        seed=int(payload.get("seed", 0)),
    )
