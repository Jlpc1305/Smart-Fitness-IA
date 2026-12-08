"""Sesiones de autenticación con cookies opacas.

Revision ID: 0003_auth_sessions
Revises: 0002_persistence
Create Date: 2026-11-11

Migración aditiva e idempotente. No elimina ni modifica datos existentes.
"""
from alembic import op

revision = "0003_auth_sessions"
down_revision = "0002_persistence"
branch_labels = None
depends_on = None


AUTH_SQL = """
CREATE TABLE IF NOT EXISTS sesion_usuario (
    id_sesion BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario BIGINT NOT NULL,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    csrf_hash VARCHAR(64) NOT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    expira_en TIMESTAMPTZ NOT NULL,
    revocado_en TIMESTAMPTZ,
    CONSTRAINT fk_sesion_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sesion_usuario
    ON sesion_usuario(id_usuario);
CREATE INDEX IF NOT EXISTS idx_sesion_expira
    ON sesion_usuario(expira_en);
"""


def upgrade() -> None:
    op.execute(AUTH_SQL)


def downgrade() -> None:
    raise RuntimeError(
        "El downgrade de autenticación está deshabilitado para no borrar sesiones "
        "ni datos de usuarios. Restaura una copia de seguridad si necesitas revertir."
    )
