# Smart Fitness AI — React + FastAPI + Gemini + MediaPipe

Este ZIP convierte el diseño de Stitch entregado por el proyecto en un prototipo funcional y editable.

## Qué está implementado

### Frontend React
- Autenticación real: registro, inicio y cierre de sesión contra FastAPI/PostgreSQL.
- Rutas privadas protegidas; sin sesión se redirige a `/login`.
- Registro / onboarding de perfil fitness.
- Dashboard principal.
- Mi Plan.
- Entrenamiento Activo con registro de series, repeticiones, carga, RPE y descanso.
- IA Coach conversacional.
- Análisis de técnica con cámara.
- Seguimiento de progreso.
- Perfil y edición de datos.
- Responsive para escritorio y móvil.
- En sesión autenticada, perfil, rutinas, entrenamientos y métricas se leen y guardan en PostgreSQL.
- El modo demo sigue usando `localStorage` y nunca escribe en PostgreSQL.
- PWA básica (`manifest.webmanifest` + service worker).

### IA real
El frontend consume un backend FastAPI. Si colocas una `GEMINI_API_KEY`, funcionan:
- `/api/ai/coach` — IA Coach con contexto de perfil, rutina y progreso.
- `/api/ai/routine` — generación de una nueva propuesta de rutina en JSON.
- `/api/ai/progress` — análisis de progreso y recomendación estructurada.

Si Gemini no está configurado o falla, el backend usa un fallback seguro y NO borra los datos del usuario.

### Estados de la IA (fase de estabilización)

La barra superior muestra el estado real:

- **IA CONFIGURADA**: FastAPI responde y existe `GEMINI_API_KEY`. No implica que la clave haya sido validada contra Google.
- **MODO DEMO**: FastAPI responde, pero no hay clave; los endpoints devuelven respuestas de respaldo.
- **SIN BACKEND**: el frontend no pudo contactar con FastAPI y trabaja solo con datos locales.

`GET /api/health` conserva `ok`, `ai_configured` y `model`, y añade `mode` (`gemini` o `demo`), `rate_limit_per_minute` y `database` (`connected`, `dialect`, `latency_ms`). Los endpoints de IA tienen un límite básico en memoria por IP (`AI_RATE_LIMIT_PER_MINUTE`, 30 por defecto) que responde `429` al superarse. La comprobación de base de datos no devuelve credenciales.

### Autenticación real (fase 2B.1)

- `POST /api/auth/register` crea el usuario y su perfil fitness inicial.
- `POST /api/auth/login` verifica la contraseña con **Argon2id** y crea una sesión opaca.
- `POST /api/auth/logout` revoca la sesión y borra las cookies.
- `GET /api/auth/me` devuelve el usuario de la sesión actual.
- `GET /api/profile` y `PUT /api/profile` leen/actualizan el perfil del usuario autenticado.
- La sesión viaja en la cookie `sf_session` (**HttpOnly**). En PostgreSQL solo se guarda su SHA-256.
- La cookie `sf_csrf` (legible por JS) y la cabecera `X-CSRF-Token` implementan double-submit ligado a la sesión; los métodos `POST/PUT/PATCH/DELETE` autenticados exigen CSRF.
- Ninguna contraseña ni token sensible se guarda en `localStorage`.
- `/inicio`, `/perfil`, `/plan`, `/entrenamiento`, `/progreso`, `/coach` y `/analisis` están bajo `ProtectedRoute`. Si la sesión expira, la API responde `401` y la app vuelve a `/login`.
- El perfil real se muestra desde PostgreSQL; María González solo aparece en el modo demo.

### Persistencia personal (fase 2B.2)

Todos los endpoints personales exigen la sesión autenticada. El backend obtiene el `id_usuario` de la
cookie `sf_session`; **nunca** acepta un `id_usuario` enviado por React. Las escrituras conservan CSRF
(`sf_csrf` + `X-CSRF-Token`) y cada consulta filtra por propietario.

| Método | Ruta | Uso |
| --- | --- | --- |
| `GET` | `/api/routines` | Rutinas del usuario, con la activa primero |
| `POST` | `/api/routines` | Crea una versión nueva y archiva la activa anterior |
| `GET` | `/api/routines/{id}` | Detalle de una rutina propia |
| `PUT` | `/api/routines/{id}` | Actualiza una rutina propia y reemplaza sus detalles |
| `GET` | `/api/exercises` | Catálogo de ejercicios |
| `GET` | `/api/workouts` | Historial propio con series individuales |
| `POST` | `/api/workouts` | Registra una sesión completa de forma atómica |
| `GET` | `/api/workouts/{id}` | Detalle de un entrenamiento propio |
| `GET` | `/api/progress/summary` | Métricas calculadas desde entrenamientos reales |

**Rutinas y Gemini**

1. React valida la forma de la respuesta de Gemini y elimina cualquier identificador temporal `ia-*`.
2. Envía `id_ejercicio` numérico solo cuando existe; en caso contrario envía `id_ejercicio: null` y el nombre.
3. El backend resuelve por `id_ejercicio` o por nombre normalizado (sin acentos, mayúsculas ni espacios repetidos).
4. Si el ejercicio no existe en el catálogo, se crea una sola vez. La migración añade el índice único funcional
   `uq_ejercicio_nombre_norm` para no duplicar identidades.
5. La rutina y todos sus detalles se guardan en una transacción. La versión la asigna el servidor.
6. Al crear una rutina `Activa`, las anteriores pasan a `Archivada` con `fecha_fin`; no se borran.
7. Si Gemini falla o devuelve una propuesta inválida, no se guarda nada y se conserva la rutina anterior.

**Entrenamientos**

- Se guardan fecha/hora, duración real, rutina (si existe), ejercicios, cada serie individual con reps,
  carga, RPE y descanso, además del agregado del detalle.
- La transacción cubre entrenamiento, detalles y series: no quedan registros parciales.
- `client_request_id` es único por usuario mediante un índice parcial. Un doble clic o reintento devuelve
  el mismo entrenamiento (`200`) en lugar de crear otro (`201`).
- La interfaz solo confirma el guardado después de recibir la respuesta del backend.

**Fórmulas de progreso** (documentadas en `backend/app/personal/service.py`)

- **Volumen** = Σ(reps × carga). Si hay series individuales se usan esas; si no, se usa el agregado
  `series_real × reps_real × carga_real`.
- **RPE promedio** = media de los RPE promedio de cada sesión; cada sesión pesa igual. El RPE de una
  sesión es la media de sus series individuales (o del detalle como respaldo).
- **Cumplimiento semanal** = sesiones completadas de la semana ISO actual ÷ `frecuencia_semana` × 100,
  con tope 100. Si no hay perfil con frecuencia, el valor es `null` y la UI muestra `—`.
- **Consistencia de 4 semanas** = sesiones completadas en los últimos 28 días ÷ (`frecuencia_semana` × 4)
  × 100, con tope 100.
- **Progreso de cargas** = (carga media de las últimas 3 sesiones − carga media de las 3 anteriores) ÷
  carga media de las 3 anteriores × 100. Solo se calcula con al menos 6 sesiones con carga.
- **Carga media de una sesión** = volumen ÷ repeticiones totales; no es un porcentaje inventado.
- Duración total y promedio se calculan solo con sesiones en estado `Completado`.
- Si no hay datos suficientes, el dashboard y Progreso muestran `—` o un estado vacío; no generan
  porcentajes de demostración dentro de una sesión real.

### Modo demo y datos locales

- El usuario puede entrar explícitamente en modo demo desde `/login`; no valida credenciales ni crea sesión autenticada.
- El modo demo se recuerda solo en `sessionStorage` (`sf_demo`).
- En modo demo el perfil y la rutina se guardan en `localStorage` (`sf_user`, `sf_routine`); el historial
  y las métricas son datos de ejemplo del navegador.
- En modo demo **no se llama** a `/api/routines`, `/api/workouts`, `/api/progress/summary` ni
  `POST /api/workouts`; PostgreSQL no se modifica.
- El layout muestra un aviso de modo demo solo cuando `dataMode === 'demo'`; la barra superior distingue `DEMO` de `SESIÓN REAL`.
- La recomendación del dashboard está marcada como **DEMO · NO PERSISTIDA**; aplicarla solo cambia su estado.
- En **Análisis IA** se distingue **MEDICIÓN REAL**, **SIN PERSONA**, **VISIBILIDAD INSUFICIENTE**, **ANÁLISIS EN PAUSA** y el **EJEMPLO DEMO** ilustrativo. El selector permite alternar entre **Tren superior (diagnóstico)** y **Sentadillas (cuerpo completo)**. El conteo y la asimetría se marcan como **EXPERIMENTALES**; no se muestra precisión inventada.
- En **Progreso**, el historial distingue sesiones **DEMO** de las **POSTGRESQL**.

### Importación de datos locales (explícita)

No se migra `localStorage` automáticamente. En una sesión real, si existe `sf_routine`, Mi Plan muestra
una tarjeta de **importación explícita**:

- valida nombre, ejercicios y rangos antes de mostrar la vista previa;
- enumera lo que se importará y evita duplicados por nombre y número de ejercicios;
- el usuario puede cancelar sin tocar el origen;
- solo elimina `sf_routine` después de que PostgreSQL confirma el guardado;
- si falla, muestra el error y conserva el dato local intacto.

El historial antiguo del navegador no se importa porque las versiones anteriores no lo persistían en
`localStorage`; esta limitación queda documentada.

### Pruebas

Backend (43 pruebas: contrato HTTP + integración PostgreSQL + autenticación + persistencia personal, sin llamar a Gemini real):

```bat
cd backend
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest tests -q
```

Las pruebas de persistencia requieren PostgreSQL en marcha y usan una base aislada terminada en `_test` (`smartfitness_test` por defecto). El fixture crea la base si no existe, aplica las migraciones y solo acepta `localhost`/`127.0.0.1`; nunca toca la base de desarrollo.

Frontend (81 pruebas con Vitest, Testing Library y jsdom):

```bat
cd frontend
npm install
npm test
```

Compilación de producción y arranque del backend:

```bat
cd frontend
npm run build

cd ..\backend
.venv\Scripts\activate
python -m uvicorn app.main:app --port 8000
```

Comprueba `http://localhost:8000/api/health` y abre `http://localhost:5173`.

> **Seguridad:** `backend/.env.example` contiene solo un marcador de posición. Si tu clave de Gemini llegó a compartirse, copiarse fuera del equipo o quedar en un archivo versionado, revócala en Google AI Studio y genera una nueva. Nunca publiques `backend/.env`.

### Visión artificial (fase 3A implementada)
La pantalla **Análisis IA** ejecuta **MediaPipe Pose Landmarker** en el navegador con un bucle
`requestAnimationFrame` limitado a 15 FPS. Procesa solo frames nuevos, dibuja el esqueleto real
sobre Canvas, calcula ángulos de rodilla, vectoriza los 33 landmarks en 99 valores, normaliza
respecto a la cadera y cuenta sentadillas con una máquina de estados experimental.

Incluye un selector de dos modos que reutiliza la misma instancia de MediaPipe:

- **Tren superior (diagnóstico):** cabeza, hombros, codos, muñecas y caderas opcionales. No exige
  rodillas ni tobillos. Calcula ángulos hombro → codo → muñeca y muestra un panel con estado de
  cámara, modelo, inferencia, pose, articulaciones, FPS, frames, visibilidad por punto y error
  técnico. Su vector propio tiene **21 valores** (7 landmarks × 3); el vector de 99 solo se guarda
  si los 33 landmarks tienen coordenadas finitas.
- **Sentadillas (cuerpo completo):** mantiene el flujo anterior sin cambios.

Los archivos WASM y el modelo `.task` de MediaPipe se sirven **localmente** desde
`frontend/public/mediapipe/wasm` y `frontend/public/mediapipe/models` (versión
fijada `0.10.35` y Pose Landmarker Lite float16), sin CDN ni peticiones remotas.
Si la carga falla, la interfaz distingue WASM no disponible, modelo `.task` no
disponible, error de inicialización y error de inferencia.

- **Real:** la cámara, la inferencia, los ángulos, el conteo y el dataset en memoria.
- **Demo:** un ejemplo ilustrativo etiquetado, sin métricas inventadas.
- **Experimental:** el conteo y la asimetría son reglas geométricas; no existe una MLP/LSTM
  entrenada ni se declara *accuracy*.
- La exportación del dataset JSON es **manual**. No se graba vídeo ni se guardan landmarks de
  forma persistente por defecto.

Consulta `docs/POSE_PIPELINE.md` para la arquitectura, el flujo, los umbrales, las limitaciones
y la preparación para MLP/LSTM.

### Bases de datos

#### PostgreSQL (fases 2A, 2B.1 y 2B.2 implementadas)

La capa de persistencia está implementada con **SQLAlchemy 2.x**, **Alembic** y **psycopg 3**:

- Configuración por variables de entorno (`DATABASE_URL`, `TEST_DATABASE_URL`, `DATABASE_CONNECT_TIMEOUT`).
- Motor con `pool_pre_ping`, tamaño de pool configurable, reciclado y liberación al apagar FastAPI.
- Transacciones explícitas mediante `session_scope()`; los repositorios hacen `flush`, no `commit`.
- `GET /api/health` informa `database.connected`, `dialect` y `latency_ms` sin exponer credenciales.
- Modelos y repositorios separados de los controladores HTTP.
- Autenticación real con Argon2id y sesiones opacas en PostgreSQL; el token original solo vive en la cookie HttpOnly.
- Rutinas versionadas, catálogo de ejercicios, entrenamientos con series individuales y métricas de progreso persistidos por usuario.

Tablas y relaciones principales:

```text
usuario
├── perfil_fitness           1:1  (ON DELETE CASCADE)
├── objetivo_personal        1:N  (ON DELETE CASCADE)
├── rutina                   1:N  (ON DELETE CASCADE)
│   └── detalle_rutina       1:N  (ON DELETE CASCADE)
│       └── ejercicio        N:1  (ON DELETE RESTRICT)
├── entrenamiento            1:N  (ON DELETE CASCADE)
│   ├── detalle_entrenamiento 1:N (ON DELETE CASCADE)
│   │   ├── serie_entrenamiento 1:N (ON DELETE CASCADE)
│   │   └── ejercicio        N:1  (ON DELETE RESTRICT)
│   └── analisis_tecnica     1:N  (ON DELETE CASCADE)
├── progreso                 1:N
├── recomendacion_ia         1:N
└── sesion_usuario           1:N  (ON DELETE CASCADE)
```

`password_hash` es obligatorio y se genera con **Argon2id**; no se almacenan contraseñas en texto plano. Las tablas nuevas de la fase 2A son `objetivo_personal` y `serie_entrenamiento`; la fase 2B.1 añade `sesion_usuario` (hash SHA-256 del token, hash CSRF, expiración y revocación); la fase 2B.2 amplía `rutina` (`sesion_hoy`, `semana_actual`, `semanas_total`, `objetivo`), `detalle_rutina` (`unidad`) y `entrenamiento` (`id_rutina`, `client_request_id`).

Rutas relevantes:

- `backend/app/config.py` — URLs y parámetros de conexión.
- `backend/app/db/session.py` — motor, `SessionLocal`, `session_scope()`, `get_db()`.
- `backend/app/db/health.py` — comprobación de salud saneada.
- `backend/app/models/entities.py` — 13 modelos y restricciones.
- `backend/app/auth/` — seguridad, esquemas, servicio, dependencias y rutas de autenticación.
- `backend/app/repositories/` — usuarios, perfiles, objetivos, ejercicios, rutinas, entrenamientos, series, sesiones e historial.
- `backend/app/personal/` — esquemas Pydantic, servicio de rutinas/entrenamientos/progreso y rutas autenticadas.
- `backend/alembic/versions/` — migraciones reproducibles (`0004_personal_data` es la última).
- `backend/tests/test_persistence.py` — 12 pruebas de integración.
- `backend/tests/test_auth.py` — 9 pruebas de autenticación.
- `backend/tests/test_personal_api.py` — 12 pruebas de rutinas, entrenamientos, series, métricas, aislamiento, CSRF e idempotencia.

#### MongoDB

`database/mongodb/init.js` sigue preparado, pero **MongoDB no se conecta en esta fase**. Se integrará más adelante para sesiones de IA y pose.

#### Docker

`docker-compose.yml` levanta PostgreSQL 16 y MongoDB 7. Para esta fase basta con PostgreSQL:

```powershell
docker compose up -d postgres
```

---

# Inicio rápido en Windows

## 1. Backend + Gemini
Abre una terminal:

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Abre `backend/.env` y reemplaza:

```env
GEMINI_API_KEY=pega_aqui_tu_api_key
```

Luego:

```bat
python -m uvicorn app.main:app --reload --port 8000
```

Prueba en el navegador:

```text
http://localhost:8000/api/health
```

Debe indicar `"mode": "gemini"` si la API Key quedó configurada, o `"mode": "demo"` si no lo está. Nunca se devuelve la clave.

## 2. Frontend React
En otra terminal:

```bat
cd frontend
npm install
npm run dev
```

Abre:

```text
http://localhost:5173
```

La app abrirá en `/login`. Si ya tienes una sesión válida, irá a `/inicio`. Las rutas privadas no son accesibles sin sesión.

---

# Ejecutar PostgreSQL y aplicar migraciones

Si tienes Docker Desktop, levanta solo PostgreSQL (recomendado para esta fase):

```powershell
docker compose up -d postgres
docker compose ps postgres
```

Aplica las migraciones desde `backend`:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL = "postgresql+psycopg://smartfitness:smartfitness@localhost:5432/smartfitness"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe check
```

Debe mostrar `0004_personal_data (head)` y `No new upgrade operations detected.` La migración `0001_baseline` es idempotente: puede ejecutarse sobre una base creada previamente con `database/postgresql/schema.sql` sin borrar datos. La `0002_persistence` solo añade tablas, columnas e índices. La `0003_auth_sessions` añade la tabla `sesion_usuario` sin modificar datos existentes. La `0004_personal_data` añade campos de rutina versionada, `unidad`, el vínculo `entrenamiento.id_rutina`, `client_request_id`, el índice único de idempotencia y el índice único normalizado del catálogo de ejercicios. Ninguna migración elimina datos.

## Registrar la primera cuenta real

1. Abre `http://localhost:5173/login` con FastAPI y PostgreSQL en marcha.
2. Pulsa **Regístrate aquí** o entra en `http://localhost:5173/registro`.
3. Completa los cuatro pasos del onboarding. La contraseña debe tener al menos 8 caracteres.
4. Al finalizar, la cuenta se crea en PostgreSQL y la sesión se inicia automáticamente con cookies HttpOnly.

Verifica el usuario y el hash Argon2id:

```powershell
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_usuario, nombre, email, fecha_registro, left(password_hash, 10) AS hash_prefijo FROM usuario ORDER BY id_usuario DESC LIMIT 5;"
```

El valor de `hash_prefijo` debe empezar por `$argon2id$`. Para comprobar la sesión:

```powershell
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_sesion, id_usuario, creado_en, expira_en, revocado_en FROM sesion_usuario ORDER BY id_sesion DESC LIMIT 5;"
```

## Verificar rutinas, entrenamientos y series con SQL

```powershell
# Rutinas por usuario, con versión y estado
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_rutina, id_usuario, nombre, version, estado, fecha_inicio, fecha_fin FROM rutina ORDER BY id_usuario, version;"

# Entrenamientos y su vínculo con la rutina
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_entrenamiento, id_usuario, id_rutina, client_request_id, fecha, duracion_real, estado FROM entrenamiento ORDER BY id_entrenamiento DESC LIMIT 10;"

# Series individuales de un entrenamiento
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT d.id_entrenamiento, e.nombre, s.numero_serie, s.reps, s.carga, s.rpe, s.descanso FROM serie_entrenamiento s JOIN detalle_entrenamiento d ON d.id_detalle_entrenamiento = s.id_detalle_entrenamiento JOIN ejercicio e ON e.id_ejercicio = d.id_ejercicio ORDER BY d.id_entrenamiento DESC, d.id_detalle_entrenamiento, s.numero_serie;"

# Comprobar que el catálogo no se duplica por mayúsculas/espacios
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT lower(btrim(nombre)) AS nombre_norm, count(*) FROM ejercicio GROUP BY 1 HAVING count(*) > 1;"
```

### Prueba manual con dos usuarios

1. Registra `usuario.a@example.com` y `usuario.b@example.com` con contraseñas distintas.
2. Con A, genera una rutina con Gemini (o importa una rutina local) y finaliza un entrenamiento
   marcando dos ejercicios y varias series.
3. Cierra sesión y entra con B. B debe ver su propio estado vacío, sin rutinas ni historial de A.
4. Intenta abrir con B una URL directa a la rutina o al entrenamiento de A; la API debe responder `404`.
5. Vuelve a entrar con A en otra ventana/sesión. La rutina, el historial y las métricas deben seguir ahí.
6. En PostgreSQL, comprueba que cada registro tiene el `id_usuario` correcto y que las series existen.
7. Repite el guardado de un entrenamiento con el mismo `client_request_id` (reintento) y verifica que
   no aparece una fila duplicada en `entrenamiento`.

Para levantar también MongoDB (no conectado a la app):

```powershell
docker compose up -d
```

Esto levanta:
- PostgreSQL: `localhost:5432`
- MongoDB: `localhost:27017`

---

# Flujo técnico de IA

```text
React / PWA
    ↓
FastAPI
    ↓
consulta contexto del usuario
    ↓
System Prompt + contexto + tarea
    ↓
Gemini API
    ↓
JSON / respuesta
    ↓
validación FastAPI
    ↓
frontend
```

La API Key nunca se coloca en React. Se mantiene únicamente en `backend/.env`.

---

# Estructura

```text
Smart_Fitness_AI_React_FullStack/
├── frontend/                 React + Vite
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── data/
│   │   ├── pages/
│   │   └── services/
│   └── public/
├── backend/                  FastAPI + Gemini
│   └── app/
├── database/
│   ├── postgresql/
│   └── mongodb/
├── reference/                Capturas originales de Stitch
├── docker-compose.yml
└── README.md
```

# Pantallas y rutas

- `/login` — inicio de sesión
- `/registro` — onboarding
- `/inicio` — dashboard
- `/plan` — rutina
- `/entrenamiento` — entrenamiento activo
- `/coach` — IA Coach
- `/analisis` — visión artificial
- `/progreso` — historial y métricas
- `/perfil` — perfil fitness

# Datos demo coherentes

La aplicación utiliza el mismo usuario demo en todas las pantallas:
- María González
- 28 años
- 168 cm
- 62.4 kg
- Intermedio
- Hipertrofia y Fuerza
- 4 días por semana
- Semana 3

Esto corrige las inconsistencias que existían entre algunas pantallas originales de Stitch.

# Limitaciones pendientes (fase 2B.2)

- La recomendación del dashboard sigue siendo contenido de demostración; no se calcula desde PostgreSQL.
- El análisis de progreso con IA recibe el contexto del cliente; no se persisten las respuestas de Gemini.
- El historial antiguo de `localStorage` no se migra automáticamente: solo se ofrece importación explícita
  para `sf_routine`. Las versiones anteriores no guardaban el historial, por lo que no hay nada que importar.
- El chat de IA Coach no se persiste.
- El borrador de entrenamiento vive en memoria/`sessionStorage` de la pestaña; si se cierra la pestaña se pierde.
- No hay edición de entrenamientos ya confirmados ni borrado desde la interfaz.
- La paginación de historial existe en la API (`limit`/`offset`) pero la UI muestra las primeras 50 sesiones.
- Siguen pendientes recuperación de contraseña, verificación de correo y rotación explícita de sesiones.

# Fase 3A implementada: MediaPipe continuo

1. **Análisis continuo:** `Technique.jsx` procesa frames con `requestAnimationFrame`, control
   de FPS, omisión de frames repetidos, pausa/reanudación y liberación de cámara y modelo.
2. **Visualización real:** se eliminaron los puntos decorativos; el esqueleto, las articulaciones
   y los ángulos se dibujan en Canvas a partir de los landmarks reales, con escalado, relación de
   aspecto y espejo.
3. **Vectorización:** `extractPoseVector` genera 99 valores (33 × 3) en el orden oficial y rechaza
   entradas incompletas, `NaN` o `Infinity`.
4. **Normalización:** `normalizePoseVector` centra en la cadera y escala con una distancia corporal
   de referencia, sin dividir por cero y conservando el vector original.
5. **Conteo de sentadillas:** máquina de estados con histéresis, armado previo, duración mínima y
   tolerancia a pérdidas breves de detección. Los umbrales son experimentales y configurables.
6. **Dataset:** muestras en memoria con sesión, frame, tiempo, landmarks, vector, vector
   normalizado, visibilidades, ángulos y versión de preprocesamiento. La exportación JSON es
   explícita; no se graba vídeo ni se envían datos a MongoDB, PostgreSQL o Gemini.
7. **Modo diagnóstico de tren superior:** selector de modo que reutiliza el landmarker, filtra el
   dibujo a 9 puntos, calcula ángulos de codo sin exigir piernas, muestra un panel de diagnóstico
   y guarda un vector propio de 21 valores. El vector de 99 queda en `null` si faltan coordenadas;
   nunca se rellenan las piernas con ceros.
8. **Pruebas:** 69 frontend y 43 backend aprobadas; build de Vite correcto.

# Preparación para la fase 3B

1. Definir un protocolo de anotación humana para técnica correcta/incorrecta; hoy no existe.
2. Segmentar secuencias por repetición usando la máquina de estados y `time_ms`.
3. Entrenar una MLP (por frame) y una LSTM (por secuencia) con división por sesión/persona.
4. Mantener la misma `preprocessing_version` entre entrenamiento e inferencia.
5. Persistir sesiones de pose en PostgreSQL solo con autorización por propietario, CSRF y
   consentimiento explícito; no conectar MongoDB todavía.
6. Evaluar Whisper/RAG/avatar 3D en fases posteriores, no en 3A.

# Auditoría de dependencias (fase 2A)

Se aplicó `npm audit fix` sin `--force`; actualizó Vite de `6.4.4` a `6.4.6` y se verificó con `npm test` (30/30) y `npm run build`.

Quedan 5 vulnerabilidades que exigen actualizaciones mayores incompatibles:

| Paquete | Severidad | Tipo | Corrección propuesta |
| --- | --- | --- | --- |
| `@vitest/mocker` | moderada | transitiva de `vitest` (dev) | `vitest@5.1.0` (mayor) |
| `tinypool` | crítica | transitiva de `vitest` (dev) | `vitest@5.1.0` (mayor) |
| `react-router` | moderada | transitiva de `react-router-dom` (runtime) | `react-router-dom@7.18.5` (mayor) |

`npm audit --omit=dev` reporta 2 vulnerabilidades moderadas de `react-router`. No se aplicaron las correcciones mayores porque requieren migraciones de API y pruebas específicas. No se ejecutó `npm audit fix --force`.
