# Artefactos de ML

Esta carpeta es la salida por defecto de `ml/datasets/build_dataset.py` y
`ml/training/train.py`. Esta vacia a proposito: **todavia no se ha entrenado
ningun modelo ni se ha generado un dataset real**.

Salidas esperadas:

- `<dataset>/dataset.csv`, `dataset.json`, `manifest.json`, `classes.json`,
  `class_mapping.json`, `splits.json`, `rejected.json`
- `run_v1/random_forest.joblib`, `run_v1/mlp.pt`, `run_v1/mlp.onnx` (opcional),
  `run_v1/classes.json`, `run_v1/class_mapping.json`,
  `run_v1/normalization.json`, `run_v1/metrics*.json`,
  `run_v1/confusion_*.csv|png`, `run_v1/model_comparison.csv`,
  `run_v1/run_metadata.json`

No incluyas aqui datasets completos ni credenciales. Los ZIP publicos se
descargan fuera del repositorio.
