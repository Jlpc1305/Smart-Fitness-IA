"""Train and evaluate a synthetic pose-augmentation candidate.

Only training rows are augmented. The photo validation/test rows and the
video participant holdout are never used for fitting or augmentation.
Generated poses are perturbations of measured landmarks, not new people.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Sequence

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)


VERSION = "pose-vector-3a.1"
LABELS = ["bad", "good"]
FEATURE_COLUMNS = [f"n{i:03d}" for i in range(99)]
MIRROR_PAIRS = [
    (11, 12), (13, 14), (15, 16), (17, 18), (19, 20), (21, 22),
    (23, 24), (25, 26), (27, 28), (29, 30), (31, 32),
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def binary_label(label: str) -> str:
    return "good" if label.strip().casefold() == "good" else "bad"


def read_photos(path: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    buckets: dict[str, tuple[list[np.ndarray], list[str]]] = {
        split: ([], []) for split in ("train", "validation", "test")
    }
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            split = row["split"].strip().casefold()
            if split not in buckets:
                continue
            vector = np.asarray([float(row[name]) for name in FEATURE_COLUMNS], dtype=np.float32)
            if vector.shape != (99,) or not np.isfinite(vector).all():
                raise ValueError(f"Pose inválida en {row.get('sample_id', 'muestra desconocida')}")
            buckets[split][0].append(vector)
            buckets[split][1].append(binary_label(row["label"]))
    return {
        split: (np.stack(features), np.asarray(labels, dtype=str))
        for split, (features, labels) in buckets.items()
    }


def read_video_repetitions(path: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    records = json.loads(path.read_text(encoding="utf-8"))
    buckets: dict[str, tuple[list[np.ndarray], list[str]]] = {
        split: ([], []) for split in ("train", "test")
    }
    for item in records:
        if item.get("preprocessing_version", VERSION) != VERSION:
            raise ValueError("Las repeticiones de video usan otra versión de preprocesamiento.")
        split = str(item["split"]).casefold()
        if split not in buckets:
            raise ValueError(f"Split de video inesperado: {split}")
        vector = np.asarray(item["vector"], dtype=np.float32)
        if vector.shape != (99,) or not np.isfinite(vector).all():
            raise ValueError("Vector de repetición de video inválido.")
        buckets[split][0].append(vector)
        buckets[split][1].append("good" if int(item["truth"]) == 1 else "bad")
    return {
        split: (np.stack(features), np.asarray(labels, dtype=str))
        for split, (features, labels) in buckets.items()
    }


def augment_pose(vector: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Apply small label-preserving camera/landmark perturbations."""
    pose = vector.astype(np.float32, copy=True).reshape(33, 3)

    if rng.random() < 0.5:
        pose = pose.copy()
        for left, right in MIRROR_PAIRS:
            pose[[left, right]] = pose[[right, left]]
        pose[:, 0] *= -1.0

    angle = np.deg2rad(rng.uniform(-3.0, 3.0))
    cosine, sine = np.cos(angle), np.sin(angle)
    x = pose[:, 0].copy()
    y = pose[:, 1].copy()
    pose[:, 0] = cosine * x - sine * y
    pose[:, 1] = sine * x + cosine * y

    # Small landmark-level detector jitter; Z receives less noise than X/Y.
    pose[:, :2] += rng.normal(0.0, 0.004, size=(33, 2)).astype(np.float32)
    pose[:, 2] += rng.normal(0.0, 0.002, size=33).astype(np.float32)
    return pose.reshape(99)


def make_augmented_training(
    features: np.ndarray,
    labels: np.ndarray,
    *,
    variants_per_pose: int,
    seed: int,
) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    synthetic_features: list[np.ndarray] = []
    synthetic_labels: list[str] = []
    for vector, label in zip(features, labels):
        for _ in range(variants_per_pose):
            synthetic_features.append(augment_pose(vector, rng))
            synthetic_labels.append(str(label))
    return (
        np.concatenate((features, np.stack(synthetic_features))),
        np.concatenate((labels, np.asarray(synthetic_labels, dtype=str))),
    )


def predict_web_json(model_path: Path, features: np.ndarray) -> np.ndarray:
    forest = json.loads(model_path.read_text(encoding="utf-8"))
    if forest.get("version") != VERSION:
        raise ValueError("El Random Forest activo usa otra versión de preprocesamiento.")
    classes = forest["classes"]
    predictions: list[str] = []
    for vector in features:
        totals = np.zeros(len(classes), dtype=np.float64)
        for tree in forest["trees"]:
            node_index = 0
            while len(tree[node_index]) == 4:
                feature, threshold, left, right = tree[node_index]
                node_index = int(left if vector[int(feature)] <= threshold else right)
            totals += np.asarray(tree[node_index], dtype=np.float64)
        predictions.append(classes[int(np.argmax(totals))])
    return np.asarray([binary_label(label) for label in predictions], dtype=str)


def predict_mixed_joblib(model_path: Path, features: np.ndarray) -> np.ndarray:
    payload = joblib.load(model_path)
    model = payload["model"]
    classes = payload["classes"]
    encoded = model.predict(features).astype(int)
    return np.asarray([classes[index] for index in encoded], dtype=str)


def evaluate(y_true: Sequence[str], y_pred: Sequence[str]) -> dict[str, Any]:
    report = classification_report(
        y_true, y_pred, labels=LABELS, output_dict=True, zero_division=0
    )
    return {
        "count": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)),
        "confusion_matrix_bad_good": confusion_matrix(y_true, y_pred, labels=LABELS).tolist(),
        "per_class": {
            label: {
                "precision": float(report[label]["precision"]),
                "recall": float(report[label]["recall"]),
                "f1": float(report[label]["f1-score"]),
                "support": int(report[label]["support"]),
            }
            for label in LABELS
        },
    }


def export_web_json(model: RandomForestClassifier, output: Path, source_hash: str, data_hash: str) -> None:
    trees: list[list[list[float | int]]] = []
    for estimator in model.estimators_:
        tree = estimator.tree_
        nodes: list[list[float | int]] = []
        for index in range(tree.node_count):
            left, right = int(tree.children_left[index]), int(tree.children_right[index])
            if left == right:
                values = np.asarray(tree.value[index][0], dtype=np.float64)
                total = float(values.sum())
                nodes.append((values / total).tolist() if total else [0.0] * len(LABELS))
            else:
                nodes.append([
                    int(tree.feature[index]),
                    float(tree.threshold[index]),
                    left,
                    right,
                ])
        trees.append(nodes)
    payload = {
        "version": VERSION,
        "classes": list(model.classes_),
        "source_model_sha256": source_hash,
        "dataset_sha256": data_hash,
        "trees": trees,
    }
    output.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos-csv", type=Path, required=True)
    parser.add_argument("--video-repetitions-json", type=Path, required=True)
    parser.add_argument("--active-model-json", type=Path, required=True)
    parser.add_argument("--previous-mixed-model", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--variants-per-pose", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.variants_per_pose < 1:
        parser.error("--variants-per-pose debe ser mayor que cero.")

    photos = read_photos(args.photos_csv)
    videos = read_video_repetitions(args.video_repetitions_json)
    photo_x, photo_y = photos["train"]
    video_train_x, video_train_y = videos["train"]
    train_x = np.concatenate((photo_x, video_train_x))
    train_y = np.concatenate((photo_y, video_train_y))
    augmented_x, augmented_y = make_augmented_training(
        train_x,
        train_y,
        variants_per_pose=args.variants_per_pose,
        seed=args.seed,
    )

    model = RandomForestClassifier(
        n_estimators=300,
        min_samples_leaf=2,
        min_samples_split=2,
        max_features="sqrt",
        class_weight="balanced",
        random_state=args.seed,
        n_jobs=-1,
    )
    model.fit(augmented_x, augmented_y)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    model_path = args.output_dir / "synthetic_candidate.joblib"
    web_path = args.output_dir / "synthetic_candidate_web.json"
    results_path = args.output_dir / "evaluation.json"
    manifest_path = args.output_dir / "manifest.json"
    joblib.dump(model, model_path)
    combined_data_hash = hashlib.sha256(
        (sha256(args.photos_csv) + sha256(args.video_repetitions_json)).encode("ascii")
    ).hexdigest()
    export_web_json(model, web_path, sha256(model_path), combined_data_hash)

    evaluations: dict[str, Any] = {}
    for split in ("validation", "test"):
        features, labels = photos[split]
        truth = np.asarray([binary_label(label) for label in labels], dtype=str)
        candidate_prediction = model.predict(features)
        active_prediction = predict_web_json(args.active_model_json, features)
        evaluations[f"photo_{split}"] = {
            "candidate_synthetic": evaluate(truth, candidate_prediction),
            "active_web_model": evaluate(truth, active_prediction),
            "active_model_test_provenance_unverified": bool(split == "test"),
        }

    video_test_x, video_test_y = videos["test"]
    candidate_video_prediction = model.predict(video_test_x)
    active_video_prediction = predict_web_json(args.active_model_json, video_test_x)
    video_scores: dict[str, Any] = {
        "candidate_synthetic": evaluate(video_test_y, candidate_video_prediction),
        "active_web_model": evaluate(video_test_y, active_video_prediction),
        "split_was_used_in_previous_model_comparisons": True,
        "warning": "Comparación exploratoria: esta reserva por participantes ya se evaluó en una iteración anterior.",
    }
    if args.previous_mixed_model:
        previous_prediction = predict_mixed_joblib(args.previous_mixed_model, video_test_x)
        video_scores["previous_mixed_candidate"] = evaluate(video_test_y, previous_prediction)
    video_records = json.loads(args.video_repetitions_json.read_text(encoding="utf-8"))
    test_records = [item for item in video_records if str(item["split"]).casefold() == "test"]
    by_participant: dict[str, Any] = {}
    for participant in sorted({str(item["participant"]) for item in test_records}):
        rows = [item for item in test_records if str(item["participant"]) == participant]
        person_x = np.stack([np.asarray(item["vector"], dtype=np.float32) for item in rows])
        person_y = np.asarray(["good" if int(item["truth"]) == 1 else "bad" for item in rows], dtype=str)
        person_candidate = model.predict(person_x)
        person_active = predict_web_json(args.active_model_json, person_x)
        by_participant[participant] = {
            "candidate_synthetic": evaluate(person_y, person_candidate),
            "active_web_model": evaluate(person_y, person_active),
        }
    video_scores["by_participant"] = by_participant
    evaluations["video_external_holdout_exploratory"] = video_scores
    parity_sets = [photos["validation"][0], photos["test"][0], video_test_x]
    parity_matches = all(
        np.array_equal(model.predict(features), predict_web_json(web_path, features))
        for features in parity_sets
    )

    report = {
        "training": {
            "real_photo_poses": int(len(photo_x)),
            "real_video_repetitions": int(len(video_train_x)),
            "real_total": int(len(train_x)),
            "synthetic_variants_per_real_pose": args.variants_per_pose,
            "synthetic_total": int(len(train_x) * args.variants_per_pose),
            "fit_total_including_real": int(len(augmented_x)),
            "class_counts_real": {label: int(np.sum(train_y == label)) for label in LABELS},
            "class_counts_after_augmentation": {label: int(np.sum(augmented_y == label)) for label in LABELS},
            "augmentation": {
                "horizontal_mirror_probability": 0.5,
                "camera_roll_degrees": [-3.0, 3.0],
                "landmark_xy_noise_std": 0.004,
                "landmark_z_noise_std": 0.002,
                "seed": args.seed,
                "only_training_split_augmented": True,
            },
        },
        "web_json_export_predictions_match_sklearn": parity_matches,
        "evaluation": evaluations,
    }
    results_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    manifest = {
        "candidate": model_path.name,
        "web_compatible_candidate_not_activated": web_path.name,
        "photos_csv_sha256": sha256(args.photos_csv),
        "video_repetitions_json_sha256": sha256(args.video_repetitions_json),
        "active_web_model_sha256": sha256(args.active_model_json),
        "scikit_learn_version": __import__("sklearn").__version__,
        "random_seed": args.seed,
        "synthetic_samples_are_not_independent_people": True,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"outputs": [str(model_path), str(web_path), str(results_path), str(manifest_path)], **report}, indent=2))


if __name__ == "__main__":
    main()
