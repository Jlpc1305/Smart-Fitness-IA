"""Línea base: crea las tablas existentes de schema.sql si aún no existen.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-11

Es idempotente para poder ejecutarse sobre una base creada previamente por
database/postgresql/schema.sql sin borrar ni duplicar nada.
"""
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


BASELINE_SQL = """
CREATE TABLE IF NOT EXISTS usuario (
    id_usuario BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    email VARCHAR(180) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    fecha_registro TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS perfil_fitness (
    id_perfil BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario BIGINT NOT NULL UNIQUE,
    edad SMALLINT CHECK (edad > 0),
    estatura NUMERIC(5,2) CHECK (estatura > 0),
    peso_actual NUMERIC(6,2) CHECK (peso_actual > 0),
    nivel_condicion VARCHAR(30) NOT NULL,
    objetivo_principal VARCHAR(100) NOT NULL,
    frecuencia_semana SMALLINT CHECK (frecuencia_semana BETWEEN 1 AND 7),
    tiempo_sesion SMALLINT CHECK (tiempo_sesion > 0),
    equipamiento TEXT,
    preferencias_ia TEXT,
    CONSTRAINT fk_perfil_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rutina (
    id_rutina BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario BIGINT NOT NULL,
    nombre VARCHAR(120) NOT NULL,
    version SMALLINT NOT NULL DEFAULT 1 CHECK (version > 0),
    fecha_inicio DATE,
    fecha_fin DATE,
    estado VARCHAR(20) NOT NULL,
    CONSTRAINT ck_rutina_fechas CHECK (fecha_fin IS NULL OR fecha_inicio IS NULL OR fecha_fin >= fecha_inicio),
    CONSTRAINT fk_rutina_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ejercicio (
    id_ejercicio BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    grupo_muscular VARCHAR(80) NOT NULL,
    nivel VARCHAR(30) NOT NULL,
    tipo_equipo VARCHAR(80)
);

CREATE TABLE IF NOT EXISTS detalle_rutina (
    id_detalle_rutina BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_rutina BIGINT NOT NULL,
    id_ejercicio BIGINT NOT NULL,
    dia_semana SMALLINT CHECK (dia_semana BETWEEN 1 AND 7),
    orden SMALLINT CHECK (orden > 0),
    series SMALLINT CHECK (series > 0),
    reps_objetivo SMALLINT CHECK (reps_objetivo > 0),
    carga_objetivo NUMERIC(7,2) CHECK (carga_objetivo >= 0),
    rir_objetivo SMALLINT CHECK (rir_objetivo >= 0),
    descanso SMALLINT CHECK (descanso >= 0),
    CONSTRAINT fk_detalle_rutina_rutina
        FOREIGN KEY (id_rutina) REFERENCES rutina(id_rutina)
        ON DELETE CASCADE,
    CONSTRAINT fk_detalle_rutina_ejercicio
        FOREIGN KEY (id_ejercicio) REFERENCES ejercicio(id_ejercicio)
        ON DELETE RESTRICT,
    CONSTRAINT uq_detalle_rutina_orden UNIQUE (id_rutina, dia_semana, orden)
);

CREATE TABLE IF NOT EXISTS progreso (
    id_progreso BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario BIGINT NOT NULL,
    fecha_medicion DATE NOT NULL,
    peso NUMERIC(6,2) CHECK (peso > 0),
    volumen_semanal NUMERIC(12,2) CHECK (volumen_semanal >= 0),
    consistencia NUMERIC(5,2) CHECK (consistencia BETWEEN 0 AND 100),
    cumplimiento NUMERIC(5,2) CHECK (cumplimiento BETWEEN 0 AND 100),
    CONSTRAINT fk_progreso_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recomendacion_ia (
    id_recomendacion BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario BIGINT NOT NULL,
    tipo VARCHAR(50) NOT NULL,
    sugerencia TEXT NOT NULL,
    confianza NUMERIC(5,2) CHECK (confianza BETWEEN 0 AND 100),
    fecha TIMESTAMPTZ NOT NULL DEFAULT now(),
    aplicada BOOLEAN NOT NULL DEFAULT false,
    CONSTRAINT fk_recomendacion_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS entrenamiento (
    id_entrenamiento BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario BIGINT NOT NULL,
    fecha TIMESTAMPTZ NOT NULL DEFAULT now(),
    duracion_real SMALLINT CHECK (duracion_real >= 0),
    estado VARCHAR(20) NOT NULL,
    CONSTRAINT fk_entrenamiento_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS detalle_entrenamiento (
    id_detalle_entrenamiento BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_entrenamiento BIGINT NOT NULL,
    id_ejercicio BIGINT NOT NULL,
    series_real SMALLINT CHECK (series_real >= 0),
    reps_real SMALLINT CHECK (reps_real >= 0),
    carga_real NUMERIC(7,2) CHECK (carga_real >= 0),
    rpe NUMERIC(3,1) CHECK (rpe BETWEEN 0 AND 10),
    descanso_real SMALLINT CHECK (descanso_real >= 0),
    CONSTRAINT fk_detalle_entrenamiento_entrenamiento
        FOREIGN KEY (id_entrenamiento) REFERENCES entrenamiento(id_entrenamiento)
        ON DELETE CASCADE,
    CONSTRAINT fk_detalle_entrenamiento_ejercicio
        FOREIGN KEY (id_ejercicio) REFERENCES ejercicio(id_ejercicio)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS analisis_tecnica (
    id_analisis BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_entrenamiento BIGINT NOT NULL,
    id_ejercicio BIGINT NOT NULL,
    fecha TIMESTAMPTZ NOT NULL DEFAULT now(),
    score_tecnica NUMERIC(5,2) CHECK (score_tecnica BETWEEN 0 AND 100),
    confianza NUMERIC(5,2) CHECK (confianza BETWEEN 0 AND 100),
    errores_detectados TEXT,
    recomendacion TEXT,
    CONSTRAINT fk_analisis_entrenamiento
        FOREIGN KEY (id_entrenamiento) REFERENCES entrenamiento(id_entrenamiento)
        ON DELETE CASCADE,
    CONSTRAINT fk_analisis_ejercicio
        FOREIGN KEY (id_ejercicio) REFERENCES ejercicio(id_ejercicio)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_rutina_usuario ON rutina(id_usuario);
CREATE INDEX IF NOT EXISTS idx_detalle_rutina_rutina ON detalle_rutina(id_rutina);
CREATE INDEX IF NOT EXISTS idx_detalle_rutina_ejercicio ON detalle_rutina(id_ejercicio);
CREATE INDEX IF NOT EXISTS idx_ejercicio_grupo_muscular ON ejercicio(grupo_muscular);
CREATE INDEX IF NOT EXISTS idx_progreso_usuario_fecha ON progreso(id_usuario, fecha_medicion DESC);
CREATE INDEX IF NOT EXISTS idx_recomendacion_usuario_fecha ON recomendacion_ia(id_usuario, fecha DESC);
CREATE INDEX IF NOT EXISTS idx_entrenamiento_usuario_fecha ON entrenamiento(id_usuario, fecha DESC);
CREATE INDEX IF NOT EXISTS idx_detalle_entrenamiento_entrenamiento ON detalle_entrenamiento(id_entrenamiento);
CREATE INDEX IF NOT EXISTS idx_detalle_entrenamiento_ejercicio ON detalle_entrenamiento(id_ejercicio);
CREATE INDEX IF NOT EXISTS idx_analisis_entrenamiento ON analisis_tecnica(id_entrenamiento);
CREATE INDEX IF NOT EXISTS idx_analisis_ejercicio ON analisis_tecnica(id_ejercicio);
"""


def upgrade() -> None:
    op.execute(BASELINE_SQL)


def downgrade() -> None:
    raise RuntimeError(
        "El downgrade de la línea base está deshabilitado para evitar operaciones destructivas. "
        "Restaura una copia de seguridad si necesitas revertir el esquema."
    )
