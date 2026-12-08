"""Pruebas de modelos y metricas.

Se omiten si scikit-learn o torch no estan instalados; el resto de la suite no
depende de ellos.
"""

from __future__ import annotations

import pytest


def _separable_dataset():
    features = []
    labels = []
    for class_index, label in enumerate(("bad back", "bad heel", "good")):
        for row in range(20):
            vector = [0.0] * 99
            vector[0] = class_index * 5.0 + row * 0.01
            vector[1] = class_index * 2.0 - row * 0.01
            vector[2] = 1.0
            features.append(vector)
            labels.append(label)
    return features, labels


def test_random_forest_learns_and_roundtrips(tmp_path):
    pytest.importorskip("sklearn")
    from ml.models.random_forest import (
        load_random_forest,
        save_random_forest,
        train_random_forest,
    )

    features, labels = _separable_dataset()
    classes = ["bad back", "bad heel", "good"]
    trained = train_random_forest(
        features, labels, classes=classes, params={"n_estimators": 50}, seed=3
    )
    predictions = trained.predict(features)
    accuracy = sum(1 for truth, pred in zip(labels, predictions) if truth == pred) / len(labels)
    assert accuracy >= 0.95
    assert trained.feature_importances() is not None

    path = save_random_forest(trained, tmp_path / "rf.joblib")
    restored = load_random_forest(path)
    assert restored.predict(features) == predictions


def test_metrics_from_real_predictions():
    pytest.importorskip("sklearn")
    from ml.evaluation.metrics import evaluate_predictions

    classes = ["bad back", "good"]
    metrics = evaluate_predictions(
        ["bad back", "good", "good", "bad back"],
        ["bad back", "good", "bad back", "bad back"],
        classes,
    )
    assert metrics["sample_count"] == 4
    assert metrics["accuracy"] == pytest.approx(0.75)
    assert metrics["confusion_matrix"] == [[2, 0], [1, 1]]
    assert metrics["confusion_matrix_labels"] == classes
    assert {item["label"] for item in metrics["per_class"]} == set(classes)


def test_mlp_learns_and_checkpoint_roundtrips(tmp_path):
    pytest.importorskip("torch")
    from ml.models.mlp_torch import (
        MLPConfig,
        load_checkpoint,
        save_checkpoint,
        train_mlp,
    )

    features, labels = _separable_dataset()
    classes = ["bad back", "bad heel", "good"]
    train_x, train_y = [], []
    val_x, val_y = [], []
    test_x, test_y = [], []
    for index, (vector, label) in enumerate(zip(features, labels)):
        row = index % 20
        if row < 14:
            train_x.append(vector)
            train_y.append(label)
        elif row < 17:
            val_x.append(vector)
            val_y.append(label)
        else:
            test_x.append(vector)
            test_y.append(label)

    assert set(train_y) == set(val_y) == set(test_y) == set(classes)

    config = MLPConfig(
        hidden_dims=(32, 16),
        dropout=0.0,
        epochs=40,
        batch_size=16,
        learning_rate=1e-2,
        weight_decay=0.0,
        patience=8,
        class_weight=None,
        device="cpu",
        seed=11,
    )
    trained = train_mlp(
        train_x, train_y, val_x, val_y, classes=classes, config=config
    )
    predictions = trained.predict(test_x)
    accuracy = sum(1 for truth, pred in zip(test_y, predictions) if truth == pred) / len(test_y)
    assert accuracy >= 0.8
    assert trained.history
    assert trained.best_epoch >= 1

    path = save_checkpoint(
        trained,
        tmp_path / "mlp.pt",
        normalization={"version": "pose-vector-3a.1"},
    )
    restored = load_checkpoint(path, device="cpu")
    assert restored.classes == classes
    assert restored.predict(test_x) == predictions
