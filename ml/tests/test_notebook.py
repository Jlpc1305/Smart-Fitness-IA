"""Pruebas estaticas del notebook de Kaggle.

No ejecuta el entrenamiento (requiere dataset y GPU/CPU con torch); comprueba
que el JSON es valido, que el codigo Python compila y que no hay rutas locales de
Windows ni credenciales.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "smartfitness_training_v1.ipynb"


@pytest.fixture(scope="module")
def notebook():
    with NOTEBOOK.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _all_source(notebook) -> str:
    chunks = []
    for cell in notebook["cells"]:
        source = cell.get("source", [])
        chunks.append("".join(source) if isinstance(source, list) else str(source))
    return "\n".join(chunks)


def test_notebook_is_valid_nbformat(notebook):
    assert notebook["nbformat"] == 4
    assert notebook["nbformat_minor"] >= 5
    assert notebook["metadata"]["language_info"]["name"] == "python"
    assert len(notebook["cells"]) >= 10


def test_code_cells_compile(notebook):
    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert len(code_cells) >= 8
    for index, cell in enumerate(code_cells):
        source = "".join(cell["source"])
        assert not source.lstrip().startswith(("!", "%"))
        compile(source, f"notebook-code-cell-{index}", "exec")
        assert cell["outputs"] == []
        assert cell["execution_count"] is None


def test_notebook_has_no_windows_paths(notebook):
    text = _all_source(notebook)
    assert not re.search(r"[A-Za-z]:\\\\", text)
    assert not re.search(r"[A-Za-z]:/", text)
    assert "Users\\\\" not in text
    assert "AppData" not in text


def test_notebook_has_no_credentials(notebook):
    text = _all_source(notebook)
    lowered = text.lower()
    for forbidden in (
        "kaggle_key",
        "kaggle_username",
        "api_key=",
        "password=",
        "secret=",
        "access_token=",
        "begin private key",
    ):
        assert forbidden not in lowered


def test_notebook_is_self_contained(notebook):
    text = _all_source(notebook)
    assert not re.search(r"(^|\\n)\\s*(from|import)\\s+ml(\\.|\\s|$)", text)
    assert "SMARTFIT_DATASET" in text
    assert "/kaggle/input" in text
    assert "/kaggle/working" in text


def test_notebook_contains_both_models_metrics_and_export(notebook):
    text = _all_source(notebook)
    assert "RandomForestClassifier" in text
    assert "class PoseMLP" in text
    assert "CrossEntropyLoss" in text
    assert "confusion_matrix" in text
    assert "f1_macro" in text
    assert "torch.save" in text
    assert "mlp.pt" in text
    assert "classes.json" in text
    assert "normalization.json" in text
    assert "pose-vector-3a.1" in text
    assert "group_id" in text


def test_notebook_does_not_use_synthetic_training_data(notebook):
    text = _all_source(notebook)
    assert "make_classification" not in text
    assert "make_blobs" not in text
    assert "np.random.rand" not in text
    assert "no se entrena con datos sinteticos" in text.lower()
