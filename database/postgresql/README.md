# PostgreSQL — Smart Fitness AI (fases 2A, 2B.1 y 2B.2)

Este directorio mantiene `schema.sql` como **línea base histórica** del modelo físico.
La fuente de verdad para cambios posteriores son las migraciones Alembic de `backend/alembic/versions/`.

## Puesta en marcha

```powershell
# Desde la raíz del proyecto
docker compose up -d postgres

# Desde backend
cd backend
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL = "postgresql+psycopg://smartfitness:smartfitness@localhost:5432/smartfitness"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe check
```

Resultado esperado: `0004_personal_data (head)` y `No new upgrade operations detected.`

## Migraciones

| Revisión | Contenido |
| --- | --- |
| `0001_baseline` | Crea de forma idempotente las 10 tablas de `schema.sql` (`CREATE TABLE IF NOT EXISTS`). Segura sobre bases ya inicializadas por Docker. |
| `0002_persistence` | Añade `objetivo_personal`, `serie_entrenamiento`, índices y columnas `creado_en`/`actualizado_en`. Solo operaciones aditivas. |
| `0003_auth_sessions` | Añade `sesion_usuario` (hash SHA-256 del token, hash CSRF, expiración y revocación). Solo operaciones aditivas. |
| `0004_personal_data` | Añade campos de rutina versionada (`sesion_hoy`, `semana_actual`, `semanas_total`, `objetivo`), `detalle_rutina.unidad`, `entrenamiento.id_rutina`, `entrenamiento.client_request_id`, el índice único parcial de idempotencia `(id_usuario, client_request_id)` y el índice único funcional `uq_ejercicio_nombre_norm`. Solo operaciones aditivas. |

Los `downgrade()` están deshabilitados con `RuntimeError` para evitar borrados accidentales.
Si se necesita revertir, se debe restaurar una copia de seguridad o crear una migración correctiva explícita.

## Modelo

- `usuario`: credenciales con `password_hash` Argon2id (nunca texto plano).
- `perfil_fitness`: 1:1 con usuario.
- `objetivo_personal`: objetivos con estado y fechas.
- `rutina` → `detalle_rutina` → `ejercicio`: rutinas y ejercicios asociados. Cada rutina tiene `version`,
  `estado` (`Activa`/`Archivada`), `fecha_inicio`/`fecha_fin` y metadatos de sesión y objetivo. Al crear una
  nueva versión activa, las anteriores pasan a `Archivada` sin borrarse.
- `entrenamiento` → `detalle_entrenamiento` → `serie_entrenamiento`: sesiones, series y repeticiones reales.
  `entrenamiento.id_rutina` conserva la rutina utilizada; `client_request_id` es único por usuario para
  impedir duplicados por doble clic o reintento.
- `analisis_tecnica`: resultados de MediaPipe/técnica.
- `progreso`, `recomendacion_ia`: seguimiento y recomendaciones.
- `sesion_usuario`: sesiones opacas de autenticación. El token real solo está en la cookie HttpOnly `sf_session`; aquí se guarda su SHA-256, el hash del token CSRF, la expiración y la revocación.

Integridad principal: FKs `ON DELETE CASCADE` para datos propiedad del usuario e hijas de una sesión;
`ON DELETE RESTRICT` para no borrar ejercicios referenciados por rutinas o entrenamientos.

## Autenticación

Endpoints: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `GET/PUT /api/profile`.

- Contraseñas con Argon2id (`argon2-cffi`).
- Cookie `sf_session`: HttpOnly, misma que el token opaco; en la base solo su SHA-256.
- Cookie `sf_csrf`: legible por JS; se envía en `X-CSRF-Token` para métodos inseguros.
- `AUTH_SESSION_MINUTES` (120 por defecto), `AUTH_REMEMBER_DAYS` (7), `AUTH_COOKIE_SECURE` (`false` en local, `true` con HTTPS) y `AUTH_COOKIE_SAMESITE` (`lax`).

Verificación rápida tras registrar una cuenta:

```powershell
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_usuario, nombre, email, left(password_hash, 10) AS hash_prefijo FROM usuario ORDER BY id_usuario DESC LIMIT 5;"
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_sesion, id_usuario, expira_en, revocado_en FROM sesion_usuario ORDER BY id_sesion DESC LIMIT 5;"
```

`hash_prefijo` debe empezar por `$argon2id$`.

## Persistencia personal y métricas

Endpoints autenticados: `GET/POST /api/routines`, `GET/PUT /api/routines/{id}`, `GET /api/exercises`,
`GET/POST /api/workouts`, `GET /api/workouts/{id}` y `GET /api/progress/summary`. El `id_usuario` se
obtiene de la sesión, nunca del payload. Las escrituras exigen CSRF.

Verificación SQL:

```powershell
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_rutina, id_usuario, nombre, version, estado, fecha_inicio, fecha_fin FROM rutina ORDER BY id_usuario, version;"
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT id_entrenamiento, id_usuario, id_rutina, client_request_id, fecha, duracion_real, estado FROM entrenamiento ORDER BY id_entrenamiento DESC LIMIT 10;"
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT d.id_entrenamiento, e.nombre, s.numero_serie, s.reps, s.carga, s.rpe, s.descanso FROM serie_entrenamiento s JOIN detalle_entrenamiento d ON d.id_detalle_entrenamiento = s.id_detalle_entrenamiento JOIN ejercicio e ON e.id_ejercicio = d.id_ejercicio ORDER BY d.id_entrenamiento DESC, s.numero_serie;"
docker compose exec postgres psql -U smartfitness -d smartfitness -c "SELECT lower(btrim(nombre)) AS nombre_norm, count(*) FROM ejercicio GROUP BY 1 HAVING count(*) > 1;"
```

Fórmulas (implementadas en `backend/app/personal/service.py`):

- Volumen = Σ(reps × carga), con series individuales o el agregado del detalle como respaldo.
- RPE promedio = media de los RPE promedio de cada sesión (cada sesión pesa igual).
- Cumplimiento semanal = sesiones completadas de la semana actual ÷ `frecuencia_semana` × 100 (tope 100).
- Consistencia 4 semanas = sesiones de los últimos 28 días ÷ (`frecuencia_semana` × 4) × 100 (tope 100).
- Progreso de cargas = (media de las últimas 3 sesiones − media de las 3 anteriores) ÷ media anterior × 100,
  solo con ≥ 6 sesiones con carga.
- Sin perfil con frecuencia o sin historial suficiente, los valores son `null` y la UI muestra `—` o un
  estado vacío; no se inventan porcentajes.

## Pruebas

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest tests -q
```

Las pruebas usan `TEST_DATABASE_URL` (por defecto `smartfitness_test`), solo en `localhost`/`127.0.0.1`
y con nombre terminado en `_test`. Si PostgreSQL no está disponible, se omiten; no se toca la base de desarrollo.

`backend/tests/test_personal_api.py` cubre 12 casos: rutina persistente entre sesiones, versionado y
reutilización del catálogo, entrenamiento recuperado en otra sesión, series individuales, métricas reales,
estado vacío, aislamiento entre usuarios, datos inválidos, idempotencia, sesión expirada, acceso no
autenticado y CSRF.
