"""Objetivos personales, series individuales y fechas de auditoría.

Revision ID: 0002_persistence
Revises: 0001_baseline
Create Date: 2026-11-11

Migración aditiva e idempotente. No elimina tablas ni columnas existentes.
"""
from alembic import op

revision = "0002_persistence"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


ADDITIVE_SQL = """
CREATE TABLE IF NOT EXISTS objetivo_personal (
    id_objetivo BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario BIGINT NOT NULL,
    tipo VARCHAR(50) NOT NULL,
    descripcion TEXT NOT NULL,
    valor_objetivo NUMERIC(10,2) CHECK (valor_objetivo IS NULL OR valor_objetivo >= 0),
    unidad VARCHAR(30),
    fecha_inicio DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_objetivo DATE,
    estado VARCHAR(20) NOT NULL DEFAULT 'activo',
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_objetivo_fechas CHECK (
        fecha_objetivo IS NULL OR fecha_inicio IS NULL OR fecha_objetivo >= fecha_inicio
    ),
    CONSTRAINT ck_objetivo_estado CHECK (estado IN ('activo', 'completado', 'cancelado')),
    CONSTRAINT fk_objetivo_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_objetivo_usuario_estado
    ON objetivo_personal(id_usuario, estado);

CREATE TABLE IF NOT EXISTS serie_entrenamiento (
    id_serie BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_detalle_entrenamiento BIGINT NOT NULL,
    numero_serie SMALLINT NOT NULL CHECK (numero_serie > 0),
    reps SMALLINT NOT NULL CHECK (reps >= 0),
    carga NUMERIC(7,2) CHECK (carga >= 0),
    rpe NUMERIC(3,1) CHECK (rpe BETWEEN 0 AND 10),
    descanso SMALLINT CHECK (descanso >= 0),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_serie_detalle_numero UNIQUE (id_detalle_entrenamiento, numero_serie),
    CONSTRAINT fk_serie_detalle
        FOREIGN KEY (id_detalle_entrenamiento)
        REFERENCES detalle_entrenamiento(id_detalle_entrenamiento)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_serie_detalle
    ON serie_entrenamiento(id_detalle_entrenamiento);

ALTER TABLE usuario
    ADD COLUMN IF NOT EXISTS actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE perfil_fitness
    ADD COLUMN IF NOT EXISTS creado_en TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE perfil_fitness
    ADD COLUMN IF NOT EXISTS actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE rutina
    ADD COLUMN IF NOT EXISTS creado_en TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE rutina
    ADD COLUMN IF NOT EXISTS actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE entrenamiento
    ADD COLUMN IF NOT EXISTS actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now();
"""


def upgrade() -> None:
    op.execute(ADDITIVE_SQL)


def downgrade() -> None:
    raise RuntimeError(
        "El downgrade de esta migración está deshabilitado para no borrar datos. "
        "Crea una migración correctiva explícita si necesitas revertir el esquema."
    )
