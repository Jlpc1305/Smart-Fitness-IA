# Smart Fitness IA - Modulo de Machine Learning (ML-01)

Infraestructura para preparar datos, entrenar y evaluar modelos propios que
clasifiquen posturas de sentadilla a partir de los 33 landmarks de MediaPipe
Pose. **MediaPipe no se entrena desde cero**: solo extrae los puntos; el modelo
aprende a interpretar el vector de 99 valores.

Este modulo es independiente de React, FastAPI y PostgreSQL. No modifica
autenticacion, base de datos, Gemini, UI ni los algoritmos de conteo.

> **Estado honesto:** se ha creado y probado la infraestructura. **No se ha
> entrenado ningun modelo ni se han generado metricas reales.** El unico modelo
> entrenado sera el que se ejecute con un dataset autorizado en esta carpeta o
> en Kaggle.

---

## 1. Estructura

```
ml/
  README.md
  requirements.txt
  configs/
    training_v1.yaml        # semillas, split, RF y MLP
    datasets.yaml           # procedencia verificada de Zenodo y Mendeley
  datasets/
    schema.py               # CSV/JSON, validacion, manifiesto, clases
    sources.py              # lectura de las estructuras publicas
    build_dataset.py        # extrae landmarks y genera dataset.csv
  preprocessing/
    pose_contract.py        # contrato de 99 valores (Python puro)
    landmarks.py            # validacion y conversion de landmarks
    mediapipe_extractor.py  # MediaPipe Python (import perezoso)
    export.py               # construccion de muestras y trazabilidad
    splits.py               # train/validation/test sin fuga
  models/
    random_forest.py        # modelo base scikit-learn
    mlp_torch.py            # MLP PyTorch + checkpoint/ONNX
  training/
    config.py               # YAML, hash y semillas
    train.py                # orquestador de entrenamiento
  evaluation/
    metrics.py              # accuracy, precision, recall, F1, confusion
  notebooks/
    smartfitness_training_v1.ipynb   # Kaggle, autocontenido
  tests/
    fixtures/js_contract_fixture.json
    test_*.py
  tools/
    generate_js_contract_fixture.mjs
  artifacts/
    README.md
```

---

## 2. Contrato de entrada (no cambiar sin romper la app)

El contrato replica exactamente
`frontend/src/services/poseVector.js` y `poseMath.js`:

| Elemento | Valor |
|---|---|
| Vector | **99 valores** = 33 landmarks x `(x, y, z)` |
| Orden | `LANDMARK_NAMES`: `nose`, ..., `left_shoulder` (11), ..., `left_hip` (23), ..., `right_foot_index` (32) |
| Fuente | `landmarks` normalizados de imagen de MediaPipe, **nunca** `worldLandmarks` |
| Centro | Punto medio de caderas (indices 23 y 24) |
| Escala | Distancia 2D hombro-cadera (X/Y) |
| Respaldo | Anchura de cadera 2D si el torso degenera |
| Eje Z | Se centra y se divide por la misma escala, pero **no** participa en la escala |
| Epsilon | `1e-6` |
| Escala cero | Devuelve el vector centrado con `normalized=false`; nunca divide por cero ni rellena huecos |
| Version | `pose-vector-3a.1` |

### Paridad JavaScript / Python

`ml/tools/generate_js_contract_fixture.mjs` empaqueta el JavaScript real con
esbuild (ya instalado con Vite), ejecuta `extractPoseVector` y
`normalizePoseVector`, y guarda casos en
`ml/tests/fixtures/js_contract_fixture.json`. `test_js_parity.py` compara la
implementacion Python contra esos valores con tolerancia `1e-9` en vectores y
`1e-12` en escala/centro.

Casos cubiertos: pose base, traslacion+escala, torso degenerado con respaldo de
cadera, escala cero, separacion solo en Z, vector con `NaN`, longitud incorrecta
y recomputo desde el vector redondeado a 6 decimales que exporta la app.

**Diferencia documentada:** el JSON del frontend redondea landmarks y vectores a
6 decimales. Al recomputar la normalizacion en Python desde esos valores, la
diferencia con `normalized_vector` es del orden de `1e-6`; las pruebas la cubren
y no se usa un scaler adicional para compensarla.

---

## 3. Datasets verificados (sin descargar los ZIP completos)

Verificacion realizada con metadatos, API publica, cola del ZIP y peticiones
HTTP Range. No se bajo ningun archivo grande.

### 3.1 Squat Dataset (Zenodo)

- DOI: `10.5281/zenodo.17558630`
- Licencia: **CC BY 4.0**, acceso abierto
- Archivo: `Dataset.zip`, **824 064 094 bytes**
- **3 806 imagenes JPEG** en 3 clases: `Good`, `Bad Back`, `Bad Heel`
- Estructura real:
  - `train/Good` 1001, `train/Bad back` 984, `train/Bad heel` 852
  - `test/Good` 310, `test/Bad Back` 338, `test/Bad Heel` 321
- Imagenes: train `3456x3456`, test `1072x1080`, vista lateral
- **No publica IDs de participante**
- Split fijo `train/` y `test/`
- Limitacion: no se puede garantizar que la misma persona no aparezca en train y
  test. Las metricas no demuestran generalizacion a personas nuevas.
- Las carpetas difieren en mayusculas (`Bad back` vs `Bad Back`). Se conserva
  `label_original` y se usa una clave canonica (`bad back`) para agrupar.

### 3.2 Multi-View Fitness Exercise Dataset (Mendeley Data v3)

- DOI: `10.17632/kgbb3yn47p.3`
- Licencia: **CC BY 4.0**, acceso abierto
- 26 sujetos, 7 ejercicios, etiquetas `good`/`bad`, vistas front/side/diagonal
- Formato MP4
- Tres ZIP de ~**3.11 GB** cada uno:
  - `Dataset Subject-wise.zip` (`3 113 825 556` B, SHA-256 `6f6bfda3...`)
  - `Dataset Exercise-wise.zip` (`3 113 452 092` B)
  - `Dataset Quality-wise.zip` (`3 113 469 788` B)
- Organizacion recomendada: **Subject-wise**:
  `subject_001/squat/good/front/*.mp4`
- **Si publica identificador de sujeto** (`subject_NNN`) y permite separar por
  participante.
- No trae split fijo.
- Limitacion: la etiqueta es calidad global `good`/`bad`, no el tipo concreto de
  error (espalda/talon). No se debe mapear a las clases de Zenodo ni inventar
  subclases.

### 3.3 Recomendacion

- **Mendeley Subject-wise** es el dataset principal para una evaluacion honesta:
  permite separacion por participante.
- **Zenodo** sirve para una comparacion rapida de 3 clases, no como validacion
  de generalizacion.
- **No se descarga nada automaticamente.** Los ZIP siguen pendientes de
  autorizacion explicita.

Detalles completos en `ml/configs/datasets.yaml`.

---

## 4. Instalacion

### 4.1 Entorno recomendado para extraer landmarks

MediaPipe suele publicar wheels para Python 3.10-3.12. El backend de este
proyecto usa Python 3.14; crea un entorno **separado** para ML:

```powershell
py -3.12 -m venv ml/.venv
ml\.venv\Scripts\python.exe -m pip install --upgrade pip
ml\.venv\Scripts\python.exe -m pip install -r ml/requirements.txt
```

Si no hay GPU, instala la build CPU de PyTorch:

```powershell
ml\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

### 4.2 Entorno actual del repositorio

El venv del backend (`Python 3.14.2`) solo tiene `pytest` y `yaml` entre las
librerias ML. Por eso:

- Las **72 pruebas del contrato, esquema, splits, etiquetas, fuentes y notebook
  se ejecutan ya** sin instalar nada.
- Las **3 pruebas de modelos/metricas se omiten** hasta instalar
  `scikit-learn`/`torch`.
- La extraccion real de landmarks requiere `mediapipe` y `opencv`.

---

## 5. Preparar el dataset

### 5.1 Descargar (manual, con autorizacion)

- Zenodo: botón de descarga de `Dataset.zip` en
  <https://zenodo.org/records/17558630>. Extrae y apunta a la carpeta que
  contiene `train/` y `test/`.
- Mendeley: descarga `Dataset Subject-wise.zip` desde
  <https://data.mendeley.com/datasets/kgbb3yn47p/3> (o via
  `https://data.mendeley.com/public-api/zip/kgbb3yn47p/download/3`). Extrae y
  apunta a `Dataset Subject-wise/`.

No se incluyen credenciales ni se automatiza la descarga.

### 5.2 Extraer landmarks y construir el CSV

Zenodo (imagenes):

```powershell
python -m ml.datasets.build_dataset `
  --dataset zenodo `
  --root "RUTA/Dataset" `
  --output ml/artifacts/zenodo
```

Mendeley (video, organizacion Subject-wise, solo squat):

```powershell
python -m ml.datasets.build_dataset `
  --dataset mendeley `
  --root "RUTA/Dataset Subject-wise" `
  --exercise squat `
  --stride 15 `
  --max-frames-per-video 40 `
  --output ml/artifacts/mendeley
```

Prueba rapida sin procesar todo:

```powershell
python -m ml.datasets.build_dataset --dataset zenodo --root "RUTA/Dataset" --limit 50 --output ml/artifacts/smoke
```

Salidas en la carpeta indicada:

| Archivo | Contenido |
|---|---|
| `dataset.csv` | Una fila por muestra, 99 features `n000..n098` + metadatos |
| `dataset.json` | Misma informacion con `features` como lista |
| `manifest.json` | Version, contrato, clases, conteos, fuentes, limitaciones |
| `classes.json` | Clases ordenadas |
| `class_mapping.json` | Etiqueta -> indice |
| `splits.json` | Asignacion y limitaciones del split |
| `rejected.json` | Muestras rechazadas con motivo (no se rellenan huecos) |

Politica de datos ausentes: si faltan coordenadas o la visibilidad de una
articulacion requerida es menor que `--min-visibility` (0.5 por defecto), la
muestra se rechaza y se registra. **Nunca se sustituye por ceros.**

### 5.3 Columnas del CSV

Metadatos: `sample_id`, `source_id`, `participant_id`, `group_id`, `label`,
`label_original`, `split`, `source_split`, `source_path`, `exercise`, `view`,
`preprocessing_version`, `vector_kind`, `landmark_count`, `visibility_min`,
`mean_visibility`, `normalized`, `scale`, `scale_source`,
`normalization_epsilon`, `center_x`, `center_y`, `center_z`.

Features: `n000` ... `n098`.

- `label`: clave canonica (minusculas, espacios colapsados) usada para entrenar.
- `label_original`: texto exacto del dataset.
- `group_id`: persona/video/sesion que no debe cruzar splits (se usa
  `participant_id` cuando existe).

---

## 6. Entrenamiento reproducible

```powershell
python -m ml.training.train --config ml/configs/training_v1.yaml
```

Opciones:

```text
--dataset RUTA.csv       Sobreescribe dataset.path
--output RUTA            Sobreescribe output.dir
--models both|rf|mlp     Modelos a entrenar
--device auto|cpu|cuda   Dispositivo de la MLP
--export-onnx            Exporta mlp.onnx
--no-plots               Omite PNG de confusion
```

La configuracion fija semilla, split, hiperparametros y carpeta de salida. El
hash SHA-256 de la configuracion se guarda en `run_metadata.json`.

### 6.1 Split y prevencion de fuga

`preprocessing/splits.py`:

1. Si todas las muestras tienen `group_id`, separa por grupo. Ningun grupo
   aparece en dos splits.
2. Si no existe, separa por muestra con estratificacion por etiqueta y registra
   la limitacion.
3. Si existe `source_split` (Zenodo), respeta `test`/`validation` y divide el
   pool `train` en train/validation.
4. `training/train.py` comprueba `group_leakage()` y **falla** si detecta un
   grupo en mas de un split.

### 6.2 Artefactos de entrenamiento

| Archivo | Contenido |
|---|---|
| `random_forest.joblib` | Modelo RF + clases + parametros + semilla |
| `mlp.pt` | `state_dict`, clases, config, historial, normalizacion, metricas |
| `mlp_metadata.json` | Clases, mapping, config, mejor epoch, normalizacion |
| `classes.json` / `class_mapping.json` | Orden de salida |
| `normalization.json` | Contrato `pose-vector-3a.1`, sin scaler extra |
| `metrics_*_validation.json` / `metrics_*_test.json` | Metricas reales |
| `metrics.json` | Metricas combinadas |
| `model_comparison.csv` | RF vs MLP por split |
| `confusion_*_test.csv` / `.png` | Matriz de confusion |
| `feature_importances.csv` | Importancia de las 99 features (RF) |
| `mlp_history.csv` | Loss y accuracy por epoch |
| `run_metadata.json` | Dataset, hash, entorno, config, limitaciones |

**No se escribe `status: completed` ni metricas si el entrenamiento falla.**

---

## 7. Notebook de Kaggle

Archivo: `ml/notebooks/smartfitness_training_v1.ipynb`.

### 7.1 Subir el dataset

1. Sube `dataset.csv` como **Kaggle Dataset** (o el ZIP de artefactos con el
   CSV). El notebook lo busca en `/kaggle/input/**/dataset.csv`.
2. Si hay varios CSV candidatos, define la variable de entorno `SMARTFIT_DATASET` con la ruta.

### 7.2 Abrir y ejecutar

1. En Kaggle: **Create > Notebook** y sube el `.ipynb`.
2. Ejecuta en CPU o elige GPU en **Settings > Accelerator** si esta disponible.
3. En **Settings > Internet**, no es necesario activarlo.
4. **Run all**.

### 7.3 Que hace el notebook

1. Comprueba Python, scikit-learn, PyTorch y CUDA.
2. Detecta CPU/GPU y fija semillas.
3. Localiza y valida el CSV (99 features finitas, etiquetas, clases).
4. Comprueba el split y falla si hay fuga por grupo. Si el CSV trae
   `source_split` oficial, debe traer tambien el `split` completo generado
   por `ml.datasets.build_dataset`.
5. Muestra la distribucion de etiquetas por split.
6. Entrena Random Forest y lo evalua en validation/test.
7. Entrena la MLP con early stopping y la evalua.
8. Dibuja matrices de confusion y guarda JSON/CSV.
9. Exporta `mlp.pt`, `random_forest.joblib`, clases, mapping, normalizacion,
   metricas, historial y `run_metadata.json`.
10. Crea `smartfit_run_v1_artifacts.zip` descargable desde **Output**.

El notebook **no entrena con datos sinteticos** y no contiene credenciales ni
rutas de Windows.

---

## 8. Interpretar las metricas

- **Accuracy:** aciertos totales. Si hay desbalance, puede enganar.
- **Precision macro:** de lo predicho como clase, cuanto era correcto,
  promediando clases por igual.
- **Recall macro:** de los ejemplos reales de una clase, cuantos se encontraron.
- **F1 macro:** media armonica de precision y recall macro.
- **Weighted:** igual que macro pero ponderando por numero de muestras.
- **Matriz de confusion:** fila = real, columna = prediccion. Los errores estan
  fuera de la diagonal.

No existe un umbral universal de "bueno". Para decidir, compara RF vs MLP en el
mismo test y revisa la matriz: un accuracy alto con una clase nunca predicha
suele indicar desbalance o fuga.

---

## 9. Compatibilidad con Smart Fitness IA

Estado comprobado del proyecto:

- El navegador carga `frontend/public/models/squat-random-forest.json`: Random
  Forest de 300 arboles, dos clases (`bad`/`good`) y contrato
  `pose-vector-3a.1`. Este archivo corresponde al experimento
  `synthetic_aug_v1`.
- MediaPipe Pose Landmarker estima puntos corporales; no se entrena como parte
  de este proyecto.
- El MLP de PyTorch sigue siendo experimental: no hay checkpoint reproducible
  ni esta integrado en React.
- El modelo web activo se entreno con 101 poses reales de entrenamiento y
  5,050 variantes sintéticas controladas. La reserva fotográfica de 21 muestras
  obtuvo 21/21; en la evaluación exploratoria de videos obtuvo 18/27, igual que
  el modelo web anterior.
- El Random Forest anterior de tres clases se conserva en
  `ml/artifacts/synthetic_aug_v1/previous_web_model_3class.json`.
- El analisis de video elige una pose cercana al punto inferior de cada
  repeticion. No mide toda la trayectoria como una secuencia temporal.

Compatibilidad del vector:

- **99 valores** en el orden compartido por frontend y Python.
- **Misma normalizacion** `pose-vector-3a.1`, sin scaler adicional.
- El modelo web serializa `classes` y arboles para inferencia local en React.
- `poseDataset.js` puede reprocesarse con
  `build_sample_from_frontend_frame()`; la prueba de paridad lo verifica.

Checklist para una futura integracion:

1. Confirmar `preprocessing_version == "pose-vector-3a.1"`.
2. Enviar `n000..n098` en el orden del contrato.
3. Aplicar `classes[index]` con el mapping exportado.
4. Validar que el runtime (ONNX/PyTorch) usa las mismas features y que el
   redondeo a 6 decimales no cambia la clase de forma inestable.
5. Medir latencia y comparar contra el modelo actual antes de activarlo.

---

## 10. Pruebas

```powershell
backend\.venv\Scripts\python.exe -m pytest ml/tests -q
```

Resultado actual en el entorno del repositorio:

```text
72 passed, 3 skipped
```

- **72 aprobadas:** contrato, paridad JS/Python, landmarks, esquema CSV/JSON,
  etiquetas, splits, fuentes, configuracion y notebook.
- **3 omitidas:** Random Forest, MLP y metricas requieren `scikit-learn`/`torch`
  (se ejecutan al instalar `ml/requirements.txt`).

Regenerar el fixture de paridad (opcional, requiere Node y dependencias del
frontend ya instaladas):

```powershell
node ml/tools/generate_js_contract_fixture.mjs
```

---

## 11. Limitaciones pendientes

1. El MLP de PyTorch no tiene un checkpoint reproducible ni metricas de
   entrenamiento verificadas; no confundirlo con el Random Forest web.
2. El modelo sintético binario ya está integrado por decisión del proyecto, pero
   no mejoro la evaluacion disponible por video. Sus variantes no representan
   personas nuevas.
3. La prueba de fotos es pequena y la fuente no aporta identificadores de
   participante; no demuestra generalizacion a personas nuevas.
4. La reserva de videos contiene 27 repeticiones de dos participantes y ya se
   habia usado en comparaciones anteriores; el resultado es exploratorio.
5. La normalizacion reduce traslacion y tamano, pero no corrige perspectiva,
   rotacion ni distorsion de lente.
6. El Random Forest web devuelve `good` o `bad` por repeticion; no distingue
   tipos de error, no es una evaluacion biomecanica continua ni una garantia de
   seguridad.
7. Los cambios quedan en el arbol de trabajo local; no se realizo commit, push
   ni merge.

---

## 12. Referencias

- Contrato JS: `frontend/src/services/poseVector.js`,
  `frontend/src/services/poseMath.js`
- Dataset JS: `frontend/src/services/poseDataset.js`
- Documentacion del pipeline: `docs/POSE_PIPELINE.md`
- Zenodo: <https://zenodo.org/records/17558630>
- Mendeley: <https://data.mendeley.com/datasets/kgbb3yn47p/3>
