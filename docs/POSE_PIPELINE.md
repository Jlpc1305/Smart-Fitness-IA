# Pipeline de pose y análisis continuo (Fase 3A)

Documento técnico del análisis experimental de movimiento con **MediaPipe Pose
Landmarker**. Esta fase transforma el análisis de un único frame en un flujo
continuo, dibuja el esqueleto real, vectoriza los 33 landmarks, cuenta
sentadillas con reglas geométricas y prepara muestras para un futuro
entrenamiento MLP/LSTM.

Incluye además un **modo diagnóstico de tren superior** pensado para validar la
cámara sin exigir que las piernas estén en el encuadre. Ambos modos reutilizan
la misma instancia del landmarker y no se mezclan entre sí.

> **Estado:** la red neuronal propia **no está entrenada ni conectada**. El
> único modelo en uso es MediaPipe Pose Landmarker (preentrenado). El conteo y
> la asimetría son reglas geométricas, no un clasificador de técnica.
>
> **Validación física:** las pruebas automatizadas y el build no sustituyen una
> prueba con cámara real. Las pruebas A–F de la sección 13 deben ejecutarse en
> Windows con una cámara conectada.

---

## 1. Arquitectura

| Archivo | Responsabilidad |
| --- | --- |
| `frontend/src/pages/Technique.jsx` | Cámara, bucle continuo, controles, HUD, métricas y exportación explícita. |
| `frontend/src/services/pose.js` | Inicialización de MediaPipe en modo `VIDEO`, fallback GPU → CPU, inferencia y liberación del modelo. |
| `frontend/src/services/poseMath.js` | Orden oficial de landmarks, conexiones, ángulos geométricos y evaluación de visibilidad. |
| `frontend/src/services/poseVector.js` | Extracción del vector de 99 valores, validación y normalización. |
| `frontend/src/services/squatCounter.js` | Máquina de estados con histéresis y umbrales configurables. |
| `frontend/src/services/poseDataset.js` | Muestras en memoria, metadatos de preprocesamiento y exportación JSON manual. |
| `frontend/src/services/upperBodyPose.js` | Ángulos de codo, vector de 21 valores, visibilidades y evaluación del tren superior. |
| `frontend/src/services/poseDrawing.js` | Dibujo del esqueleto y ángulos sobre Canvas, con escalado, aspecto y espejo. |
| `frontend/src/services/camera.js` | Permisos de cámara y liberación idempotente de pistas. |

No se modifican autenticación, Gemini, PostgreSQL, rutinas ni entrenamientos.
Tampoco se introduce MongoDB ni un modelo nuevo.

---

## 2. Flujo de captura e inferencia

```
Cámara
  → getUserMedia(video, sin audio)
  → <video> (frames del navegador)
  → requestAnimationFrame
  → control de FPS + comprobación de currentTime
  → MediaPipe Pose Landmarker (modo VIDEO)
  → 33 landmarks normalizados de imagen
  → [modo sentadillas] dibujo completo + rodillas + vector 99 + normalización
  → [modo diagnóstico]   dibujo filtrado + codos + vector superior 21
  → ángulos articulares
  → [modo sentadillas] máquina de estados de sentadilla
  → conteo, asimetría y feedback experimental
  → muestra en memoria (exportación JSON solo si el usuario lo pide)
```

### Modos de análisis

| Modo | Landmarks dibujados | Ángulos | Vector guardado |
| --- | --- | --- | --- |
| `squat` (inicial) | 33, con tronco, brazos y piernas | Rodillas, caderas y codos | 99 + normalizado |
| `upper` (diagnóstico) | 0, 11–16 y 23–24 si son visibles | Codos (hombro → codo → muñeca) | 21 propios + 99 solo si los 33 son finitos |

- Cambiar de modo **no reinicia la cámara** ni vuelve a cargar MediaPipe. Reinicia
  el contador de sentadillas, limpia el canvas y conserva la sesión de dataset de
  cada modo por separado (`sessionsRef`).
- El modo inicial sigue siendo `squat` para no alterar el comportamiento previo.
- En modo diagnóstico, la ausencia de rodillas o tobillos **no** impide calcular
  los ángulos de codo.

### Control del bucle

- `requestAnimationFrame` mantiene el flujo ligado al refresco del navegador.
- `TARGET_FPS = 15` limita las inferencias para no bloquear la interfaz.
- Se compara `video.currentTime` con el último frame procesado y se omite el
  frame si no cambió. Así no se infiere dos veces la misma imagen.
- El timestamp enviado a MediaPipe es monótono; el servicio lo corrige si dos
  llamadas comparten milisegundo.
- Al pausar se cancela el `requestAnimationFrame`. Al detener o desmontar se
  cancelan el bucle, la cámara y el modelo.
- El modelo se inicializa una sola vez por sesión y se libera con `close()` al
  detener el análisis o abandonar la pantalla.

### Fallback GPU/CPU

`getPoseLandmarker()` intenta crear el landmarker con `delegate: 'GPU'`. Si el
navegador no lo permite, reintenta con `'CPU'`. La interfaz muestra el delegate
activo en la tarjeta de cámara.

### Recursos locales (WASM y modelo)

MediaPipe **no** carga WASM ni el modelo `.task` desde un CDN. `pose.js`
construye las rutas a partir de `import.meta.env.BASE_URL`:

- `POSE_WASM_ROOT` → `/mediapipe/wasm` (o `<base>/mediapipe/wasm`).
- `POSE_MODEL_URL` → `/mediapipe/models/pose_landmarker_lite.task`
  (o `<base>/mediapipe/models/...`).

- Los seis archivos (`vision_wasm_internal.*`, `vision_wasm_module_internal.*`
  y `vision_wasm_nosimd_internal.*`) viven en `frontend/public/mediapipe/wasm/`
  y Vite los copia a `dist/mediapipe/wasm/` al compilar.
- El modelo oficial **Pose Landmarker Lite (float16)** se descargó de
  `https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task`
  y se guardó en `frontend/public/mediapipe/models/pose_landmarker_lite.task`
  (5 777 746 bytes, SHA-256 `59929e1d…90d574a`). Vite lo copia a
  `dist/mediapipe/models/`.
- La versión está fijada en `0.10.35` en `package.json`, `package-lock.json` y
  `MEDIAPIPE_VERSION`. Los archivos WASM locales se copiaron del paquete
  instalado; no se mezclan versiones.
- No se hace ningún `HEAD` remoto ni se pide nada a `storage.googleapis.com`
  en tiempo de ejecución.
- `frontend/src/test/mediapipeAssets.test.js` impide reintroducir el CDN roto
  (`cdn.jsdelivr.net`) o el modelo remoto, verifica que los seis WASM existen y
  coinciden por SHA-256 con el paquete, y comprueba que el `.task` local tiene el
  tamaño/hash esperados y contiene los dos detectores TFLite (`TFL3`), no HTML.

Los errores muestran su causa y se clasifican como `WASM_UNAVAILABLE`,
`MODEL_UNAVAILABLE`, `INIT_FAILED` o `INFERENCE_ERROR`; una persona no
detectada se informa como estado normal, no como error técnico.

### Permisos y liberación

- `getUserMedia` se solicita solo tras pulsar **Activar cámara**.
- Un permiso denegado se muestra como aviso; no se simula una medición.
- `stopStream()` detiene **todas** las pistas y desvincula `srcObject`.
- La limpieza es idempotente y se ejecuta al detener la cámara y al desmontar.

---

## 3. Los 33 landmarks

MediaPipe devuelve 33 puntos con `x`, `y`, `z` y `visibility`. El orden es fijo
y **no debe reordenarse**: define la posición de cada coordenada en el vector.

| Índice | Nombre | Índice | Nombre |
| --- | --- | --- | --- |
| 0 | nose | 17 | left_pinky |
| 1 | left_eye_inner | 18 | right_pinky |
| 2 | left_eye | 19 | left_index |
| 3 | left_eye_outer | 20 | right_index |
| 4 | right_eye_inner | 21 | left_thumb |
| 5 | right_eye | 22 | right_thumb |
| 6 | right_eye_outer | 23 | left_hip |
| 7 | left_ear | 24 | right_hip |
| 8 | right_ear | 25 | left_knee |
| 9 | mouth_left | 26 | right_knee |
| 10 | mouth_right | 27 | left_ankle |
| 11 | left_shoulder | 28 | right_ankle |
| 12 | right_shoulder | 29 | left_heel |
| 13 | left_elbow | 30 | right_heel |
| 14 | right_elbow | 31 | left_foot_index |
| 15 | left_wrist | 32 | right_foot_index |
| 16 | right_wrist | | |

- `x` e `y` están normalizados respecto al ancho y alto de la imagen.
- `z` representa profundidad relativa a la cadera; su escala no es métrica.
- `visibility` estima cuánto se ve el punto (0–1). No es una probabilidad
  calibrada de que la articulación sea correcta.
- Se usan los **landmarks de imagen**. `worldLandmarks` se recibe como
  referencia, pero no se mezcla con el vector sin una transformación explícita.

---

## 4. Vectorización: 99 valores

`extractPoseVector(landmarks)` produce un arreglo plano:

```
[ x0, y0, z0, x1, y1, z1, ..., x32, y32, z32 ]
```

- Longitud exacta: **33 × 3 = 99**.
- Orden oficial: el de la tabla anterior.
- Solo se aceptan números finitos.
- Si faltan landmarks, falta una coordenada o aparece `NaN`/`Infinity`, se lanza
  `PoseVectorError`. Nunca se rellena con ceros, porque un cero simularía una
  articulación en el origen.
- `validatePoseVector(vector)` devuelve `{ valid, errors }` sin lanzar, para
  poder mostrar el motivo.
- `extractVisibilityVector(landmarks)` devuelve las 33 visibilidades en el
  mismo orden.

### 4.1 Vector independiente del modo diagnóstico (21 valores)

`upperBodyPose.js` define un vector **propio** para el tren superior:

```
[ x0,y0,z0, x11,y11,z11, x12,y12,z12, x13,y13,z13,
  x14,y14,z14, x15,y15,z15, x16,y16,z16 ]
```

- Longitud exacta: **7 landmarks × 3 = 21**.
- Orden fijo: nariz (0), hombro izq. (11), hombro der. (12), codo izq. (13),
  codo der. (14), muñeca izq. (15), muñeca der. (16).
- Las caderas (23, 24) se dibujan de forma opcional si son visibles, pero **no
  forman parte del vector**.
- Si falta un punto o contiene `NaN`/`Infinity`, se lanza `PoseVectorError`
  (`MISSING_UPPER_BODY_LANDMARK`). No se rellena con ceros.
- La muestra del dataset incluye también `vector` y `normalized_vector` de 99
  valores **solo si los 33 landmarks tienen coordenadas finitas**. En caso
  contrario ambos quedan en `null` y `normalization.reason` indica
  `full_body_landmarks_unavailable`.
- El contrato `pose-vector-3a.1` no cambia: el vector de 99 sigue siendo el
  mismo cuando está disponible.

---

## 5. Normalización

`normalizePoseVector(vector, options)`:

1. Centra las coordenadas en el punto medio de la **cadera** (landmarks 23 y 24).
2. Calcula una escala corporal de referencia:
   - distancia entre el punto medio de los hombros (11, 12) y el de la cadera
     (23, 24);
   - si esa distancia es degenerada, usa la anchura de cadera (23–24).
3. Divide las 99 coordenadas entre la escala.
4. Devuelve:

```js
{
  vector,            // 99 valores normalizados
  normalized,        // false si la escala fue cero
  scale,             // escala aplicada
  center,            // centro usado
  scaleSource,       // 'torso' | 'hip-width' | 'none'
  preprocessingVersion
}
```

- La escala usa X/Y por defecto (`useZForScale: false`), porque el eje Z de
  imagen es más ruidoso.
- Si la escala es menor que `epsilon` (1e-6), **no se divide**: se devuelve el
  vector centrado con `normalized: false`, `scale: 0` y sin NaN.
- El vector original siempre está disponible: la muestra guarda `vector` y
  `normalized_vector`.
- Los parámetros son configurables, pero entrenamiento e inferencia deben usar
  la misma versión (`pose-vector-3a.1`).

### Limitaciones de la normalización

Centrar y escalar reduce traslación y tamaño aparente, pero **no elimina todos
los errores de perspectiva**:

- una cámara lateral y una frontal producen proyecciones distintas;
- el eje Z es relativo y puede cambiar con la distancia;
- la rotación del torso, la oclusión y la ropa holgada alteran los landmarks;
- la distancia hombro-cadera depende de la postura (por ejemplo, al inclinarse);
- no corrige la distorsión de la lente ni la altura de la cámara.

Para MLP/LSTM conviene mantener una perspectiva consistente y aumentar la
variedad de datos antes de asumir generalización.

---

## 6. Ángulos articulares

`angleDegrees(a, b, c)` calcula el ángulo en el vértice `b`:

```text
ángulo = acos( (BA · BC) / (|BA| · |BC|) ) · 180 / π
```

- Devuelve `null` si falta un punto o un segmento mide cero.
- No redondea internamente; la interfaz redondea para mostrar.
- Se calculan rodillas (23-25-27 y 24-26-28), caderas y codos.
- El conteo usa **solo las rodillas**.
- En el modo diagnóstico, `upperBodyAngles(landmarks)` calcula únicamente los
  codos con **hombro → codo → muñeca**:
  - izquierdo: 11 → 13 → 15;
  - derecho: 12 → 14 → 16.
- Un codo solo se informa si sus **tres** landmarks superan la visibilidad 0.5.
  Si falta uno, el valor es `null`; la interfaz muestra `--` y no inventa un
  ángulo.
- Brazo extendido ≈ 180°; al flexionar, el ángulo disminuye.
- La asimetría es `|rodilla_izq − rodilla_der|`. Superar 12° se marca como
  **asimetría geométrica experimental**, no como técnica incorrecta.

---

## 7. Conteo de sentadillas

Máquina de estados en `squatCounter.js`:

```
sin_deteccion → preparado → descenso → posicion_inferior → ascenso → repeticion_completada
                     ↑                                                   │
                     └───────────────────────────────────────────────────┘
```

### Estados

| Estado | Significado |
| --- | --- |
| `sin_deteccion` | No hay pose o faltan ángulos fiables. |
| `preparado` | Persona visible; se espera un descenso. |
| `descenso` | Rodilla por debajo de `descendingAngle`. |
| `posicion_inferior` | Rodilla por debajo de `bottomAngle`. |
| `ascenso` | Rodilla supera `ascendingAngle` desde abajo. |
| `repeticion_completada` | Se alcanzó `standingAngle` y se contó una repetición. |

### Umbrales por defecto (experimentales)

| Parámetro | Valor | Uso |
| --- | --- | --- |
| `standingAngle` | 160° | Extensión suficiente para armar/iniciar. |
| `descendingAngle` | 145° | Inicio del descenso. |
| `bottomAngle` | 100° | Flexión profunda. |
| `ascendingAngle` | 120° | Abandona la posición inferior. |
| `minRepDurationMs` | 300 ms | Evita rebotes. |
| `maxRepDurationMs` | 10 000 ms | Descarta transiciones anormalmente lentas. |
| `lostFrameToleranceMs` | 400 ms | Pérdida breve sin reiniciar la fase. |
| `smoothingAlpha` | 0.5 | Media exponencial del ángulo de rodilla. |

### Protecciones contra dobles conteos

- **Histéresis:** los umbrales de bajada y subida están separados; una
  oscilación alrededor de un único valor no genera otra repetición.
- **Armado:** solo se inicia un descenso después de observar una extensión
  suficiente (`standingAngle`). Si la persona reaparece ya agachada, no se
  cuenta una repetición.
- **Duración mínima:** descensos demasiado rápidos no cuentan.
- **Estado efímero:** tras contar, el estado pasa por `repeticion_completada` y
  vuelve a `preparado`; hace falta un nuevo descenso completo.
- **Pérdida de detección:** una pérdida menor de 400 ms conserva la fase. Una
  pérdida mayor reinicia la fase pero **conserva las repeticiones ya contadas**.

### Qué significa el conteo

- Una repetición completada **no** implica técnica correcta.
- La asimetría se calcula por separado y se etiqueta como experimental.
- La futura clasificación neuronal de técnica no existe en esta fase.
- No se muestra precisión, exactitud ni confianza de un modelo propio.

---

## 8. Dataset

Cada muestra (`createFrameRecord`) contiene:

```json
{
  "frame_index": 0,
  "time_ms": 450,
  "time_s": 0.45,
  "landmark_count": 33,
  "landmarks": [{ "index": 0, "name": "nose", "x": 0.5, "y": 0.4, "z": -0.1, "visibility": 0.99 }],
  "vector": ["... 99 números ..."],
  "normalized_vector": ["... 99 números ..."],
  "normalization": {
    "applied": true,
    "scale_source": "torso",
    "scale": 0.31,
    "center": [0.5, 0.6, 0.0],
    "preprocessing_version": "pose-vector-3a.1"
  },
  "visibility": ["... 33 valores ..."],
  "angles": {
    "left_knee": 92.4,
    "right_knee": 96.1,
    "left_hip": null,
    "right_hip": null,
    "left_elbow": null,
    "right_elbow": null
  },
  "detection": { "detected": true, "low_visibility": false, "visibility": 0.98 },
  "counter": { "state": "descenso", "reps": 0, "average_knee": 94.2 },
  "mirrored": true,
  "labels": { "technique": null, "source": "none" }
}
```

- `session_id`, fecha de inicio, ejercicio, modo, versión del dataset y
  `frame_count` van en la raíz del JSON exportado.
- **No hay etiquetas humanas.** `labels.technique` es siempre `null` y
  `labels.source` es `"none"`. No se inventa “correcta/incorrecta”.
- Límite por defecto: 1800 frames en memoria. Al alcanzarlo se dejan de añadir
  muestras y se avisa en la interfaz; las anteriores no se borran.
- **Nueva sesión** descarta las muestras actuales tras pedir confirmación y
  reinicia el contador. **Reiniciar conteo** solo pone las repeticiones a cero y
  conserva el dataset.
- La exportación se ejecuta **solo** al pulsar **Exportar JSON**. Usa `Blob` y
  `URL.createObjectURL`; no hace peticiones de red.
- No se graba vídeo. No se guardan coordenadas en `localStorage`,
  `sessionStorage`, PostgreSQL, MongoDB ni Gemini.
- Al recargar la página, las muestras en memoria desaparecen.

### Muestras del modo diagnóstico

`createUpperBodyFrameRecord` genera una muestra con `mode: "upper_body"` y:

```json
{
  "upper_body": {
    "landmark_indices": [0, 11, 12, 13, 14, 15, 16],
    "landmark_names": ["Nariz", "Hombro izq.", "Hombro der.", "Codo izq.", "Codo der.", "Muñeca izq.", "Muñeca der."],
    "vector_length": 21,
    "vector": ["... 21 números ..."],
    "visibility": ["... 7 valores ..."]
  },
  "vector": null,
  "normalized_vector": null,
  "normalization": {
    "applied": false,
    "reason": "full_body_landmarks_unavailable",
    "preprocessing_version": "pose-vector-3a.1"
  },
  "angles": { "left_elbow": 174.2, "right_elbow": 176.8 },
  "detection": {
    "detected": true,
    "low_visibility": false,
    "angles_ready": true,
    "visible_count": 9,
    "missing_required": []
  }
}
```

- `vector` y `normalized_vector` pasan a tener 99 valores solo cuando los 33
  landmarks son finitos. Las piernas **nunca** se rellenan con ceros.
- Si falta un punto del tren superior, la muestra no se guarda y el error se
  registra en el servicio; el dibujo y la inferencia continúan.
- Cada modo conserva su propia sesión. El nombre del archivo exportado incluye
  el modo: `smartfit-pose-upper-<timestamp>.json` o
  `smartfit-pose-squat-<timestamp>.json`.

---

## 9. Visualización Canvas

- El `<video>` usa `object-fit: contain`; el canvas calcula el rectángulo real
  de la imagen dentro del contenedor (`computeFitRect`).
- El dibujo se recalcula en cada frame y en cada cambio de tamaño, usando
  `devicePixelRatio` para nitidez.
- Se dibujan conexiones de tronco, brazos y piernas, articulaciones destacadas
  y los ángulos de rodilla con etiqueta.
- En el modo diagnóstico (`drawPose` con `landmarkFilter`, `connections` y
  `angleMode: 'elbows'`) solo se dibujan los puntos 0, 11–16 y 23–24, las
  conexiones del tren superior y los ángulos de codo. El resto de landmarks no
  se pinta, aunque MediaPipe los devuelva como predicción.
- Solo se dibujan huesos y ángulos cuando ambos extremos superan el umbral de
  visibilidad (0.5). Los puntos con baja visibilidad se atenúan.
- El modo espejo está activo por defecto: el video se voltea con CSS y las
  coordenadas X se reflejan en el canvas para que el esqueleto coincida.
- Se eliminaron los puntos y huesos decorativos que simulaban un esqueleto.

---

## 10. Limitaciones conocidas

- **Perspectiva:** una vista frontal y una lateral no son equivalentes. La
  normalización no corrige la proyección.
- **Iluminación y contraste:** afectan la detección y la visibilidad.
- **Oclusión:** ropa holgada, brazos cruzados o muebles pueden ocultar rodillas.
- **Eje Z:** profundidad relativa, no métrica.
- **Cámara:** `getUserMedia` requiere contexto seguro (`localhost` o HTTPS).
- **Rendimiento:** el límite de 15 FPS reduce carga, pero un equipo lento puede
  bajar de esa tasa. La inferencia se ejecuta en el hilo principal.
- **Una persona:** `numPoses: 1`; no hay seguimiento multiusuario.
- **Conteo:** calibrado con umbrales geométricos, no con un dataset validado.
- **Modo diagnóstico:** valida la inferencia y los ángulos de codo, no la
  técnica de un ejercicio. Tampoco corrige la oclusión de un brazo.
- **Etiquetas:** no existen anotaciones humanas; no se puede afirmar precisión.
- **Privacidad:** el video no sale del navegador, pero el usuario debe otorgar
  permiso explícito y puede detener la cámara en cualquier momento.

---

## 11. Inferencia MediaPipe vs reglas vs clasificador propio

| Capa | Qué hace | Estado |
| --- | --- | --- |
| MediaPipe Pose Landmarker | Detecta 33 landmarks por frame. | Implementado (modelo preentrenado). |
| Reglas geométricas | Ángulos, asimetría, máquina de estados. | Implementado (experimental). |
| Clasificador MLP/LSTM | Etiquetaría técnica a partir de secuencias. | **No entrenado ni conectado**. |

No se debe presentar el conteo como “técnica correcta” ni usar expresiones como
“precisión del modelo” para las reglas geométricas.

---

## 12. Preparación para MLP y LSTM

El dataset ya ofrece la estructura mínima:

- **MLP por frame:** entrada de 99 valores normalizados + visibilidades +
  ángulos; salida futura de clasificación/etiqueta.
- **LSTM temporal:** secuencia de vectores de 99 valores (o 99 + ángulos) por
  repetición; requiere segmentar por `counter.state`/`frame_index` y usar
  `time_ms` para el muestreo.
- **Consistencia:** conservar `preprocessing_version` y la misma configuración
  de normalización entre entrenamiento e inferencia.
- **Etiquetas:** deberán provenir de anotación humana explícita o de un
  protocolo validado; hoy no existen.
- **Separación de datos:** dividir por sesión/persona, no por frame, para evitar
  fuga de información entre train y test.
- **Límites:** no entrenar con un único usuario, una sola cámara o una sola
  perspectiva.

La fase 3A **no entrena** estos modelos ni declara métricas de accuracy.

---

## 13. Cómo probar con cámara en Windows

1. Arranca PostgreSQL y el backend:

   ```bat
   cd backend
   .venv\Scripts\activate
   python -m uvicorn app.main:app --port 8000
   ```

2. Arranca el frontend:

   ```bat
   cd frontend
   npm run dev
   ```

3. Abre `http://localhost:5173`, entra en **Análisis IA**.
4. Pulsa **Activar cámara** y acepta el permiso del navegador.
5. Elige el modo en el selector superior:
   - **Tren superior (diagnóstico):** para las pruebas A–F.
   - **Sentadillas (cuerpo completo):** flujo anterior de cuerpo entero.
6. Pulsa **Iniciar análisis**. En modo diagnóstico deberías ver el panel
   **Diagnóstico MediaPipe** con cámara, modelo, inferencia, pose,
   articulaciones, FPS, frames y visibilidad por punto.
7. Comprueba que no se muestra “análisis correcto” solo por tener la cámara
   encendida: cada estado debe estar marcado por separado.

### Pruebas manuales A–F (tren superior)

| Prueba | Acción | Resultado esperado |
| --- | --- | --- |
| **A** | Muestra cabeza y hombros dentro del encuadre. | Los puntos 0, 11 y 12 siguen el movimiento; el panel indica pose detectada y un número de landmarks visibles. |
| **B** | Extiende el brazo izquierdo. | El ángulo del codo izquierdo se aproxima a 180°. |
| **C** | Flexiona el brazo izquierdo. | El ángulo del codo izquierdo disminuye respecto a B. |
| **D** | Repite B y C con el brazo derecho. | El ángulo del codo derecho responde igual; el izquierdo no se inventa si queda oculto. |
| **E** | Sal del encuadre y vuelve a entrar. | Aparece “Sin persona” y, al volver, se recupera la detección sin reiniciar la cámara. |
| **F** | Pulsa **Pausar**, **Reanudar** y **Detener análisis**. | El FPS se detiene en pausa, se reanuda el bucle y detener libera el modelo. La cámara sigue activa hasta pulsar **Detener cámara**. |

8. Para sentadillas, cambia al modo **Sentadillas**, colócate de cuerpo entero,
   con buena luz y unos 2–3 metros de distancia, y realiza repeticiones
   completas. El contador debe subir una vez por repetición.
9. Pulsa **Exportar JSON** solo si quieres guardar las muestras de esa sesión.
   El archivo incluye el modo en el nombre.
10. Pulsa **Detener cámara** o sal de la pantalla para liberar cámara y modelo.

Si la cámara no aparece, comprueba que otra aplicación no la esté usando y que
el navegador tenga permiso para `localhost`.

---

## 14. Pruebas automatizadas

`frontend/src/test/posePipeline.test.js` cubre con datos **sintéticos**:

1. Vector de exactamente 99 elementos.
2. Orden correcto de las coordenadas.
3. Rechazo de landmarks incompletos o con `NaN`/`Infinity`.
4. Validación sin excepciones y mensajes de error.
5. Normalización consistente ante traslación y escala.
6. División por cero sin NaN.
7. Ángulos geométricos y casos degenerados.
8. Una sentadilla completa cuenta exactamente una repetición.
9. Oscilaciones no duplican el conteo.
10. Pérdida temporal de detección.
11. Reinicio explícito del contador.
12. Liberación de todas las pistas de cámara.

`frontend/src/test/upperBodyPose.test.js` cubre el modo diagnóstico:

1. Ángulo de codo ≈ 180° con el brazo extendido.
2. Ángulo de codo ≈ 90° con el brazo flexionado.
3. `null` cuando falta un punto o su visibilidad es insuficiente.
4. Torso sin piernas: los ángulos de codo siguen disponibles.
5. Vector de 21 valores, orden y longitudes.
6. Error específico sin rellenar ceros.
7. Visibilidades de los 7 puntos.
8. Muestra con vector de 99 solo si los 33 landmarks son finitos.
9. Muestra sin piernas con `vector`/`normalized_vector` en `null`.

`frontend/src/test/technique.test.jsx` verifica que la pantalla no permite
iniciar el análisis sin cámara, que el demo está etiquetado, el cambio entre
modos, que el diagnóstico no exige piernas, la pausa/reanudación/detención y el
error técnico cuando el modelo no se inicializa.

`frontend/src/test/mediapipeAssets.test.js` comprueba que `pose.js` no usa el
CDN de jsDelivr ni el modelo remoto, que la versión `0.10.35` coincide en
código/`package.json`/paquete instalado, que los seis archivos WASM existen en
`public/mediapipe/wasm` con el mismo SHA-256 que el paquete, que los binarios
tienen cabecera WASM válida (no HTML del fallback de Vite) y que el modelo
`.task` local tiene el tamaño/hash esperados y contiene dos detectores TFLite
(`TFL3`).

`frontend/src/test/poseInference.test.js` verifica que `detectLandmarks`
devuelve `null` sin persona y que un fallo de `detectForVideo` se informa como
`INFERENCE_ERROR` conservando la causa original.

**Resultado actual:** 81 pruebas frontend y 43 backend aprobadas; `npm run build`
correcto. Los seis archivos WASM y el modelo `.task` se sirven con HTTP 200
tanto en Vite como en `vite preview` desde `dist`. Esto no valida la cámara
física: las pruebas A–F siguen siendo manuales.
