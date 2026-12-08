"""Pruebas de configuracion reproducible."""

from __future__ import annotations

import json

import pytest

from ml.training.config import (
    ConfigError,
    DEFAULT_CONFIG,
    config_hash,
    load_config,
    resolve_path,
    validate_config,
)


def test_default_config_is_valid_and_paths_resolve():
    validate_config(DEFAULT_CONFIG)
    resolved = resolve_path("ml/artifacts/dataset.csv")
    assert resolved.is_absolute()
    assert resolved.as_posix().endswith("ml/artifacts/dataset.csv")


def test_training_v1_is_loadable_and_has_stable_hash():
    path = resolve_path("ml/configs/training_v1.yaml")
    config = load_config(path)
    assert config["experiment"]["seed"] == 42
    assert config["mlp"]["hidden_dims"] == [128, 64]
    assert config["random_forest"]["n_estimators"] == 300
    assert config["models"] == {"random_forest": True, "mlp": True}
    assert len(config["_config_hash"]) == 64
    assert config_hash(config) == config["_config_hash"]


def test_invalid_split_ratios_are_rejected(tmp_path):
    payload = json.loads(json.dumps(DEFAULT_CONFIG))
    payload["split"]["test"] = 0.5
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError, match="sumar 1.0"):
        load_config(path)


def test_invalid_mlp_values_are_rejected(tmp_path):
    payload = json.loads(json.dumps(DEFAULT_CONFIG))
    payload["mlp"]["epochs"] = 0
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError, match="epochs"):
        load_config(path)
