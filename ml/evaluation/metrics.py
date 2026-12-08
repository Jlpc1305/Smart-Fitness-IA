"""Metricas de evaluacion y matriz de confusion.

Todas las metricas se calculan con las predicciones reales del conjunto de
evaluacion. Nunca se rellenan valores ni se estiman resultados.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from ..models.random_forest import MLDependencyError


def require_sklearn_metrics() -> Any:
    try:
        from sklearn import metrics  # type: ignore
    except ImportError as error:  # pragma: no cover - depende del entorno
        raise MLDependencyError(
            "scikit-learn no esta instalado. Instala las dependencias del modulo ML "
            "con: python -m pip install -r ml/requirements.txt"
        ) from error
    return metrics


def evaluate_predictions(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    classes: Sequence[str],
) -> Dict[str, Any]:
    """Accuracy, precision, recall, F1 y matriz de confusion.

    Las metricas macro tratan todas las clases por igual; las weighted tienen en
    cuenta el soporte. Se incluye el desglose por clase.
    """

    if len(y_true) != len(y_pred):
        raise ValueError("y_true e y_pred deben tener la misma longitud.")
    if not y_true:
        raise ValueError("No hay muestras para evaluar.")

    metrics = require_sklearn_metrics()
    classes = list(classes)
    class_to_index = {label: index for index, label in enumerate(classes)}
    unknown = sorted(
        {label for label in (*y_true, *y_pred) if label not in class_to_index}
    )
    if unknown:
        raise ValueError(f"Etiquetas fuera de classes: {unknown}.")

    true_indices = [class_to_index[label] for label in y_true]
    pred_indices = [class_to_index[label] for label in y_pred]
    labels = list(range(len(classes)))

    matrix = metrics.confusion_matrix(true_indices, pred_indices, labels=labels)
    precision, recall, f1, support = metrics.precision_recall_fscore_support(
        true_indices, pred_indices, labels=labels, zero_division=0
    )

    def weighted(values: Sequence[float]) -> float:
        total = sum(support)
        if total == 0:
            return 0.0
        return float(sum(float(value) * int(count) for value, count in zip(values, support)) / total)

    per_class = []
    for index, label in enumerate(classes):
        per_class.append(
            {
                "label": label,
                "precision": float(precision[index]),
                "recall": float(recall[index]),
                "f1": float(f1[index]),
                "support": int(support[index]),
            }
        )

    return {
        "sample_count": len(y_true),
        "classes": classes,
        "accuracy": float(metrics.accuracy_score(true_indices, pred_indices)),
        "precision_macro": float(
            metrics.precision_score(true_indices, pred_indices, labels=labels, average="macro", zero_division=0)
        ),
        "recall_macro": float(
            metrics.recall_score(true_indices, pred_indices, labels=labels, average="macro", zero_division=0)
        ),
        "f1_macro": float(
            metrics.f1_score(true_indices, pred_indices, labels=labels, average="macro", zero_division=0)
        ),
        "precision_weighted": weighted(precision),
        "recall_weighted": weighted(recall),
        "f1_weighted": weighted(f1),
        "per_class": per_class,
        "confusion_matrix": [[int(value) for value in row] for row in matrix.tolist()],
        "confusion_matrix_labels": classes,
    }


def save_metrics(metrics_payload: Mapping[str, Any], path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        json.dump(dict(metrics_payload), handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return output


def save_confusion_matrix_csv(
    matrix: Sequence[Sequence[int]],
    classes: Sequence[str],
    path: str | Path,
) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["real\\prediccion", *classes])
        for label, row in zip(classes, matrix):
            writer.writerow([label, *[int(value) for value in row]])
    return output


def plot_confusion_matrix(
    matrix: Sequence[Sequence[int]],
    classes: Sequence[str],
    path: str | Path,
    *,
    title: str = "Matriz de confusion",
) -> Path:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt  # type: ignore
    except ImportError as error:  # pragma: no cover - depende del entorno
        raise MLDependencyError(
            "matplotlib no esta instalado; se omite el PNG. Instala "
            "ml/requirements.txt para generar graficos."
        ) from error

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(max(4.0, len(classes) * 1.6), max(3.5, len(classes) * 1.4)))
    image = axis.imshow(matrix, cmap="Blues")
    axis.set_title(title)
    axis.set_xlabel("Prediccion")
    axis.set_ylabel("Real")
    axis.set_xticks(range(len(classes)), labels=classes, rotation=45, ha="right")
    axis.set_yticks(range(len(classes)), labels=classes)
    threshold = max((max(row) for row in matrix), default=0) / 2.0
    for row_index, row in enumerate(matrix):
        for column_index, value in enumerate(row):
            axis.text(
                column_index,
                row_index,
                str(int(value)),
                ha="center",
                va="center",
                color="white" if value > threshold else "black",
            )
    figure.colorbar(image, ax=axis)
    figure.tight_layout()
    figure.savefig(output, dpi=150)
    plt.close(figure)
    return output


def summarize(metrics_payload: Mapping[str, Any]) -> str:
    return (
        f"accuracy={metrics_payload.get('accuracy', 0):.4f} "
        f"f1_macro={metrics_payload.get('f1_macro', 0):.4f} "
        f"precision_macro={metrics_payload.get('precision_macro', 0):.4f} "
        f"recall_macro={metrics_payload.get('recall_macro', 0):.4f}"
    )
