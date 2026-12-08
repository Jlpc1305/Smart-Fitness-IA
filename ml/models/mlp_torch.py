"""MLP de PyTorch para clasificar vectores de pose normalizados.

El modelo consume exactamente el vector de 99 valores del contrato
``pose-vector-3a.1``. No se anade ningun scaler: la normalizacion ya viene
aplicada por ``preprocessing.pose_contract``. Esto mantiene la compatibilidad
con el frontend.

Importaciones de torch perezosas para no romper las pruebas del contrato.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..preprocessing.pose_contract import POSE_VECTOR_LENGTH, PREPROCESSING_VERSION
from .random_forest import MLDependencyError


def require_torch() -> Any:
    try:
        import torch  # type: ignore
    except ImportError as error:  # pragma: no cover - depende del entorno
        raise MLDependencyError(
            "torch no esta instalado. En Kaggle activa GPU y usa una imagen con "
            "PyTorch; en local: python -m pip install -r ml/requirements.txt"
        ) from error
    return torch


@dataclass(frozen=True)
class MLPConfig:
    input_dim: int = POSE_VECTOR_LENGTH
    hidden_dims: Tuple[int, ...] = (128, 64)
    dropout: float = 0.2
    epochs: int = 80
    batch_size: int = 64
    learning_rate: float = 1e-3
    weight_decay: float = 1e-4
    patience: int = 10
    class_weight: Optional[str] = None
    device: str = "auto"
    seed: int = 42

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any], *, seed: int = 42) -> "MLPConfig":
        data = dict(values or {})
        hidden = data.pop("hidden_dims", (128, 64))
        if isinstance(hidden, list):
            hidden = tuple(int(value) for value in hidden)
        elif isinstance(hidden, (int, str)):
            hidden = (int(hidden),)
        else:
            hidden = tuple(int(value) for value in hidden)
        data.pop("seed", None)
        data.pop("device", None)
        device = str((values or {}).get("device", "auto"))
        return cls(hidden_dims=hidden, device=device, seed=int(seed), **data)

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["hidden_dims"] = list(self.hidden_dims)
        return payload


def set_torch_seed(seed: int) -> None:
    torch = require_torch()
    random.seed(seed)
    try:
        import numpy as np  # type: ignore

        np.random.seed(seed)
    except ImportError:
        pass
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    if hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def resolve_device(preference: str = "auto") -> str:
    torch = require_torch()
    choice = (preference or "auto").casefold()
    if choice == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    if choice == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("Se pidio CUDA pero torch.cuda.is_available() es False.")
    if choice not in ("cpu", "cuda"):
        raise ValueError("device debe ser 'auto', 'cpu' o 'cuda'.")
    return choice


def build_mlp(
    input_dim: int,
    n_classes: int,
    hidden_dims: Sequence[int] = (128, 64),
    dropout: float = 0.2,
) -> Any:
    torch = require_torch()
    from torch import nn

    if input_dim != POSE_VECTOR_LENGTH:
        raise ValueError(
            f"El MLP espera {POSE_VECTOR_LENGTH} features y recibio {input_dim}."
        )
    layers: List[Any] = []
    previous = input_dim
    for width in hidden_dims:
        layers.append(nn.Linear(previous, int(width)))
        layers.append(nn.ReLU())
        if dropout > 0:
            layers.append(nn.Dropout(float(dropout)))
        previous = int(width)
    layers.append(nn.Linear(previous, n_classes))
    return nn.Sequential(*layers)


@dataclass
class TrainedMLP:
    model: Any
    classes: List[str]
    config: MLPConfig
    device: str
    history: List[Dict[str, float]]
    best_epoch: int
    best_val_loss: Optional[float]

    def predict_proba(self, features: Sequence[Sequence[float]]) -> List[List[float]]:
        torch = require_torch()
        self.model.eval()
        batches: List[List[float]] = []
        with torch.no_grad():
            for start in range(0, len(features), 512):
                chunk = features[start:start + 512]
                tensor = torch.tensor(chunk, dtype=torch.float32, device=self.device)
                probabilities = torch.softmax(self.model(tensor), dim=1)
                batches.extend(probabilities.cpu().tolist())
        return batches

    def predict(self, features: Sequence[Sequence[float]]) -> List[str]:
        probabilities = self.predict_proba(features)
        return [self.classes[max(range(len(row)), key=row.__getitem__)] for row in probabilities]


def _to_index(labels: Sequence[str], class_to_index: Mapping[str, int]) -> List[int]:
    unknown = sorted({label for label in labels if label not in class_to_index})
    if unknown:
        raise ValueError(f"Etiquetas fuera de classes: {unknown}.")
    return [class_to_index[label] for label in labels]


def _class_weights(labels: Sequence[str], classes: Sequence[str]) -> List[float]:
    counts = {label: 0 for label in classes}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    total = sum(counts.values())
    weights = []
    for label in classes:
        count = counts[label]
        weights.append(total / (len(classes) * count) if count else 0.0)
    return weights


def train_mlp(
    train_features: Sequence[Sequence[float]],
    train_labels: Sequence[str],
    val_features: Sequence[Sequence[float]],
    val_labels: Sequence[str],
    *,
    classes: Sequence[str],
    config: MLPConfig,
) -> TrainedMLP:
    """Entrena con early stopping sobre la perdida de validacion."""

    torch = require_torch()
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset

    if len(train_features) != len(train_labels):
        raise ValueError("train_features y train_labels deben coincidir.")
    if len(val_features) != len(val_labels):
        raise ValueError("val_features y val_labels deben coincidir.")
    if not train_features:
        raise ValueError("No hay muestras de entrenamiento.")

    set_torch_seed(config.seed)
    device = resolve_device(config.device)
    class_to_index = {label: index for index, label in enumerate(classes)}

    x_train = torch.tensor(train_features, dtype=torch.float32)
    y_train = torch.tensor(_to_index(train_labels, class_to_index), dtype=torch.long)
    x_val = torch.tensor(val_features, dtype=torch.float32) if val_features else None
    y_val = (
        torch.tensor(_to_index(val_labels, class_to_index), dtype=torch.long)
        if val_labels
        else None
    )

    generator = torch.Generator()
    generator.manual_seed(config.seed)
    train_loader = DataLoader(
        TensorDataset(x_train, y_train),
        batch_size=int(config.batch_size),
        shuffle=True,
        generator=generator,
        num_workers=0,
        drop_last=False,
    )

    model = build_mlp(
        POSE_VECTOR_LENGTH,
        len(classes),
        hidden_dims=config.hidden_dims,
        dropout=config.dropout,
    ).to(device)

    weight_tensor = None
    if config.class_weight == "balanced":
        weight_tensor = torch.tensor(
            _class_weights(train_labels, classes), dtype=torch.float32, device=device
        )
    criterion = nn.CrossEntropyLoss(weight=weight_tensor)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=float(config.learning_rate),
        weight_decay=float(config.weight_decay),
    )

    history: List[Dict[str, float]] = []
    best_val_loss = math.inf
    best_state: Optional[Dict[str, Any]] = None
    best_epoch = 0
    epochs_without_improvement = 0

    for epoch in range(1, int(config.epochs) + 1):
        model.train()
        running_loss = 0.0
        seen = 0
        for batch_x, batch_y in train_loader:
            batch_x = batch_x.to(device)
            batch_y = batch_y.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(batch_x)
            loss = criterion(logits, batch_y)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item()) * len(batch_x)
            seen += len(batch_x)
        train_loss = running_loss / max(1, seen)

        val_loss: Optional[float] = None
        val_accuracy: Optional[float] = None
        if x_val is not None and y_val is not None and len(y_val):
            model.eval()
            with torch.no_grad():
                logits = model(x_val.to(device))
                val_loss = float(criterion(logits, y_val.to(device)).item())
                predictions = logits.argmax(dim=1).cpu()
                val_accuracy = float((predictions == y_val).float().mean().item())

        record = {"epoch": float(epoch), "train_loss": train_loss}
        if val_loss is not None:
            record["val_loss"] = val_loss
        if val_accuracy is not None:
            record["val_accuracy"] = val_accuracy
        history.append(record)

        monitored = val_loss if val_loss is not None else train_loss
        if monitored < best_val_loss - 1e-6:
            best_val_loss = monitored
            best_epoch = epoch
            best_state = {
                key: value.detach().cpu().clone()
                for key, value in model.state_dict().items()
            }
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
            if config.patience and epochs_without_improvement >= int(config.patience):
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()

    return TrainedMLP(
        model=model,
        classes=list(classes),
        config=config,
        device=device,
        history=history,
        best_epoch=best_epoch,
        best_val_loss=None if best_val_loss is math.inf else best_val_loss,
    )


def save_checkpoint(
    trained: TrainedMLP,
    path: str | Path,
    *,
    normalization: Mapping[str, Any] | None = None,
    metrics: Mapping[str, Any] | None = None,
) -> Path:
    torch = require_torch()
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format_version": "smartfit-mlp/1.0",
        "preprocessing_version": PREPROCESSING_VERSION,
        "vector_length": POSE_VECTOR_LENGTH,
        "state_dict": trained.model.state_dict(),
        "classes": trained.classes,
        "config": trained.config.to_dict(),
        "device": trained.device,
        "history": trained.history,
        "best_epoch": trained.best_epoch,
        "best_val_loss": trained.best_val_loss,
        "normalization": dict(normalization or {}),
        "metrics": dict(metrics or {}),
    }
    torch.save(payload, output)
    return output


def load_checkpoint(path: str | Path, *, device: str = "auto") -> TrainedMLP:
    torch = require_torch()
    resolved_device = resolve_device(device)
    payload = torch.load(Path(path), map_location=resolved_device)
    config_payload = dict(payload.get("config", {}))
    classes = list(payload["classes"])
    config = MLPConfig(
        input_dim=int(config_payload.get("input_dim", POSE_VECTOR_LENGTH)),
        hidden_dims=tuple(int(value) for value in config_payload.get("hidden_dims", (128, 64))),
        dropout=float(config_payload.get("dropout", 0.0)),
        epochs=int(config_payload.get("epochs", 0)),
        batch_size=int(config_payload.get("batch_size", 64)),
        learning_rate=float(config_payload.get("learning_rate", 1e-3)),
        weight_decay=float(config_payload.get("weight_decay", 0.0)),
        patience=int(config_payload.get("patience", 0)),
        class_weight=config_payload.get("class_weight"),
        device=resolved_device,
        seed=int(config_payload.get("seed", 42)),
    )
    model = build_mlp(
        POSE_VECTOR_LENGTH,
        len(classes),
        hidden_dims=config.hidden_dims,
        dropout=config.dropout,
    )
    model.to(resolved_device)
    model.load_state_dict(payload["state_dict"])
    model.eval()
    return TrainedMLP(
        model=model,
        classes=classes,
        config=config,
        device=resolved_device,
        history=list(payload.get("history", [])),
        best_epoch=int(payload.get("best_epoch", 0)),
        best_val_loss=payload.get("best_val_loss"),
    )


def export_onnx(trained: TrainedMLP, path: str | Path, *, opset: int = 17) -> Path:
    """Exporta el MLP a ONNX para futuras integraciones fuera de Python."""

    torch = require_torch()
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(1, POSE_VECTOR_LENGTH, dtype=torch.float32, device=trained.device)
    trained.model.eval()
    torch.onnx.export(
        trained.model,
        dummy,
        str(output),
        input_names=["pose_vector"],
        output_names=["logits"],
        dynamic_axes={"pose_vector": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=opset,
    )
    return output


def write_model_metadata(
    trained: TrainedMLP,
    path: str | Path,
    *,
    normalization: Mapping[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, Any] = {
        "format_version": "smartfit-mlp-metadata/1.0",
        "preprocessing_version": PREPROCESSING_VERSION,
        "vector_length": POSE_VECTOR_LENGTH,
        "classes": trained.classes,
        "class_mapping": {label: index for index, label in enumerate(trained.classes)},
        "config": trained.config.to_dict(),
        "best_epoch": trained.best_epoch,
        "best_val_loss": trained.best_val_loss,
        "normalization": dict(normalization or {}),
    }
    if extra:
        payload.update(dict(extra))
    with output.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return output
