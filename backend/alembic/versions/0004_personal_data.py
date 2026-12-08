"""Persistencia personal: rutinas versionadas, vínculo entrenamiento-rutina e idempotencia.

Revision ID: 0004_personal_data
Revises: 0003_auth_sessions
Create Date: 2026-11-11

Migración exclusivamente aditiva. No elimina tablas, columnas ni datos.
"""
from alembic import op

revision = "0004_personal_data"
down_revision = "0003_auth_sessions"
branch_labels = None
depends_on = None


ADDITIVE_SQL = """
ALTER TABLE rutina
    ADD COLUMN IF NOT EXISTS sesion_hoy VARCHAR(120);
ALTER TABLE rutina
    ADD COLUMN IF NOT EXISTS semana_actual SMALLINT NOT NULL DEFAULT 1;
ALTER TABLE rutina
    ADD COLUMN IF NOT EXISTS semanas_total SMALLINT NOT NULL DEFAULT 1;
ALTER TABLE rutina
    ADD COLUMN IF NOT EXISTS objetivo VARCHAR(100);

ALTER TABLE detalle_rutina
    ADD COLUMN IF NOT EXISTS unidad VARCHAR(30);

ALTER TABLE entrenamiento
    ADD COLUMN IF NOT EXISTS id_rutina BIGINT;
ALTER TABLE entrenamiento
    ADD COLUMN IF NOT EXISTS client_request_id VARCHAR(64);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_entrenamiento_rutina'
    ) THEN
        ALTER TABLE entrenamiento
            ADD CONSTRAINT fk_entrenamiento_rutina
            FOREIGN KEY (id_rutina) REFERENCES rutina(id_rutina)
            ON DELETE SET NULL;
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_entrenamiento_usuario_request
    ON entrenamiento(id_usuario, client_request_id)
    WHERE client_request_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_entrenamiento_rutina
    ON entrenamiento(id_rutina);

-- Evita duplicar ejercicios del catálogo por diferencias de mayúsculas o
-- espacios. La resolución funcional del servicio también normaliza acentos.
CREATE UNIQUE INDEX IF NOT EXISTS uq_ejercicio_nombre_norm
    ON ejercicio (lower(btrim(nombre)));
"""


def upgrade() -> None:
    op.execute(ADDITIVE_SQL)


def downgrade() -> None:
    raise RuntimeError(
        "El downgrade de persistencia personal está deshabilitado para no borrar "
        "rutinas, entrenamientos ni series. Restaura una copia de seguridad si "
        "necesitas revertir."
    )
