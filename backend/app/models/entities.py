"""Modelos SQLAlchemy alineados con database/postgresql/schema.sql.

Las tablas nuevas de esta fase son objetivo_personal y serie_entrenamiento.
Los campos creado_en/actualizado_en se añaden mediante la migración 0002.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    desc,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Usuario(Base):
    __tablename__ = "usuario"

    id_usuario: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    perfil: Mapped[Optional[PerfilFitness]] = relationship(
        back_populates="usuario",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
    objetivos: Mapped[list[ObjetivoPersonal]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )
    rutinas: Mapped[list[Rutina]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )
    entrenamientos: Mapped[list[Entrenamiento]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )
    progresos: Mapped[list[Progreso]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )
    recomendaciones: Mapped[list[RecomendacionIA]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )
    sesiones: Mapped[list[SesionUsuario]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )


class PerfilFitness(Base):
    __tablename__ = "perfil_fitness"
    __table_args__ = (
        CheckConstraint("edad > 0", name="ck_perfil_edad"),
        CheckConstraint("estatura > 0", name="ck_perfil_estatura"),
        CheckConstraint("peso_actual > 0", name="ck_perfil_peso"),
        CheckConstraint(
            "frecuencia_semana BETWEEN 1 AND 7", name="ck_perfil_frecuencia"
        ),
        CheckConstraint("tiempo_sesion > 0", name="ck_perfil_tiempo"),
    )

    id_perfil: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    edad: Mapped[Optional[int]] = mapped_column(SmallInteger)
    estatura: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    peso_actual: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))
    nivel_condicion: Mapped[str] = mapped_column(String(30), nullable=False)
    objetivo_principal: Mapped[str] = mapped_column(String(100), nullable=False)
    frecuencia_semana: Mapped[Optional[int]] = mapped_column(SmallInteger)
    tiempo_sesion: Mapped[Optional[int]] = mapped_column(SmallInteger)
    equipamiento: Mapped[Optional[str]] = mapped_column(Text)
    preferencias_ia: Mapped[Optional[str]] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    usuario: Mapped[Usuario] = relationship(back_populates="perfil")


class ObjetivoPersonal(Base):
    __tablename__ = "objetivo_personal"
    __table_args__ = (
        CheckConstraint(
            "valor_objetivo IS NULL OR valor_objetivo >= 0",
            name="ck_objetivo_valor",
        ),
        CheckConstraint(
            "fecha_objetivo IS NULL OR fecha_inicio IS NULL OR fecha_objetivo >= fecha_inicio",
            name="ck_objetivo_fechas",
        ),
        CheckConstraint(
            "estado IN ('activo', 'completado', 'cancelado')",
            name="ck_objetivo_estado",
        ),
        Index("idx_objetivo_usuario_estado", "id_usuario", "estado"),
    )

    id_objetivo: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    valor_objetivo: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    unidad: Mapped[Optional[str]] = mapped_column(String(30))
    fecha_inicio: Mapped[date] = mapped_column(
        Date, nullable=False, server_default=func.current_date()
    )
    fecha_objetivo: Mapped[Optional[date]] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'activo'")
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    usuario: Mapped[Usuario] = relationship(back_populates="objetivos")


class Rutina(Base):
    __tablename__ = "rutina"
    __table_args__ = (
        CheckConstraint("version > 0", name="ck_rutina_version"),
        CheckConstraint(
            "fecha_fin IS NULL OR fecha_inicio IS NULL OR fecha_fin >= fecha_inicio",
            name="ck_rutina_fechas",
        ),
        Index("idx_rutina_usuario", "id_usuario"),
    )

    id_rutina: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"), nullable=False
    )
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("1")
    )
    sesion_hoy: Mapped[Optional[str]] = mapped_column(String(120))
    semana_actual: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("1")
    )
    semanas_total: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("1")
    )
    objetivo: Mapped[Optional[str]] = mapped_column(String(100))
    fecha_inicio: Mapped[Optional[date]] = mapped_column(Date)
    fecha_fin: Mapped[Optional[date]] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    usuario: Mapped[Usuario] = relationship(back_populates="rutinas")
    detalles: Mapped[list[DetalleRutina]] = relationship(
        back_populates="rutina",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DetalleRutina.orden",
    )


class Ejercicio(Base):
    __tablename__ = "ejercicio"
    __table_args__ = (
        Index("idx_ejercicio_grupo_muscular", "grupo_muscular"),
    )

    id_ejercicio: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    grupo_muscular: Mapped[str] = mapped_column(String(80), nullable=False)
    nivel: Mapped[str] = mapped_column(String(30), nullable=False)
    tipo_equipo: Mapped[Optional[str]] = mapped_column(String(80))

    detalles_rutina: Mapped[list[DetalleRutina]] = relationship(
        back_populates="ejercicio"
    )
    detalles_entrenamiento: Mapped[list[DetalleEntrenamiento]] = relationship(
        back_populates="ejercicio"
    )
    analisis: Mapped[list[AnalisisTecnica]] = relationship(back_populates="ejercicio")


class DetalleRutina(Base):
    __tablename__ = "detalle_rutina"
    __table_args__ = (
        UniqueConstraint(
            "id_rutina", "dia_semana", "orden", name="uq_detalle_rutina_orden"
        ),
        CheckConstraint(
            "dia_semana BETWEEN 1 AND 7", name="ck_detalle_rutina_dia"
        ),
        CheckConstraint("orden > 0", name="ck_detalle_rutina_orden"),
        CheckConstraint("series > 0", name="ck_detalle_rutina_series"),
        CheckConstraint(
            "reps_objetivo > 0", name="ck_detalle_rutina_reps"
        ),
        CheckConstraint(
            "carga_objetivo >= 0", name="ck_detalle_rutina_carga"
        ),
        CheckConstraint("rir_objetivo >= 0", name="ck_detalle_rutina_rir"),
        CheckConstraint("descanso >= 0", name="ck_detalle_rutina_descanso"),
        Index("idx_detalle_rutina_rutina", "id_rutina"),
        Index("idx_detalle_rutina_ejercicio", "id_ejercicio"),
    )

    id_detalle_rutina: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_rutina: Mapped[int] = mapped_column(
        ForeignKey("rutina.id_rutina", ondelete="CASCADE"), nullable=False
    )
    id_ejercicio: Mapped[int] = mapped_column(
        ForeignKey("ejercicio.id_ejercicio", ondelete="RESTRICT"), nullable=False
    )
    dia_semana: Mapped[Optional[int]] = mapped_column(SmallInteger)
    orden: Mapped[Optional[int]] = mapped_column(SmallInteger)
    series: Mapped[Optional[int]] = mapped_column(SmallInteger)
    reps_objetivo: Mapped[Optional[int]] = mapped_column(SmallInteger)
    carga_objetivo: Mapped[Optional[Decimal]] = mapped_column(Numeric(7, 2))
    unidad: Mapped[Optional[str]] = mapped_column(String(30))
    rir_objetivo: Mapped[Optional[int]] = mapped_column(SmallInteger)
    descanso: Mapped[Optional[int]] = mapped_column(SmallInteger)

    rutina: Mapped[Rutina] = relationship(back_populates="detalles")
    ejercicio: Mapped[Ejercicio] = relationship(back_populates="detalles_rutina")


class Progreso(Base):
    __tablename__ = "progreso"
    __table_args__ = (
        CheckConstraint("peso > 0", name="ck_progreso_peso"),
        CheckConstraint(
            "volumen_semanal >= 0", name="ck_progreso_volumen"
        ),
        CheckConstraint(
            "consistencia BETWEEN 0 AND 100", name="ck_progreso_consistencia"
        ),
        CheckConstraint(
            "cumplimiento BETWEEN 0 AND 100", name="ck_progreso_cumplimiento"
        ),
        Index(
            "idx_progreso_usuario_fecha", "id_usuario", desc("fecha_medicion")
        ),
    )

    id_progreso: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"), nullable=False
    )
    fecha_medicion: Mapped[date] = mapped_column(Date, nullable=False)
    peso: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2))
    volumen_semanal: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    consistencia: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    cumplimiento: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))

    usuario: Mapped[Usuario] = relationship(back_populates="progresos")


class RecomendacionIA(Base):
    __tablename__ = "recomendacion_ia"
    __table_args__ = (
        CheckConstraint(
            "confianza BETWEEN 0 AND 100", name="ck_recomendacion_confianza"
        ),
        Index("idx_recomendacion_usuario_fecha", "id_usuario", desc("fecha")),
    )

    id_recomendacion: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)
    sugerencia: Mapped[str] = mapped_column(Text, nullable=False)
    confianza: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    aplicada: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )

    usuario: Mapped[Usuario] = relationship(back_populates="recomendaciones")


class Entrenamiento(Base):
    __tablename__ = "entrenamiento"
    __table_args__ = (
        CheckConstraint(
            "duracion_real >= 0", name="ck_entrenamiento_duracion"
        ),
        Index("idx_entrenamiento_usuario_fecha", "id_usuario", desc("fecha")),
        Index("idx_entrenamiento_rutina", "id_rutina"),
        Index(
            "uq_entrenamiento_usuario_request",
            "id_usuario",
            "client_request_id",
            unique=True,
            postgresql_where=text("client_request_id IS NOT NULL"),
        ),
    )

    id_entrenamiento: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"), nullable=False
    )
    id_rutina: Mapped[Optional[int]] = mapped_column(
        ForeignKey("rutina.id_rutina", ondelete="SET NULL")
    )
    client_request_id: Mapped[Optional[str]] = mapped_column(String(64))
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    duracion_real: Mapped[Optional[int]] = mapped_column(SmallInteger)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    usuario: Mapped[Usuario] = relationship(back_populates="entrenamientos")
    rutina: Mapped[Optional[Rutina]] = relationship()
    detalles: Mapped[list[DetalleEntrenamiento]] = relationship(
        back_populates="entrenamiento",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DetalleEntrenamiento(Base):
    __tablename__ = "detalle_entrenamiento"
    __table_args__ = (
        CheckConstraint(
            "series_real >= 0", name="ck_detalle_entrenamiento_series"
        ),
        CheckConstraint(
            "reps_real >= 0", name="ck_detalle_entrenamiento_reps"
        ),
        CheckConstraint(
            "carga_real >= 0", name="ck_detalle_entrenamiento_carga"
        ),
        CheckConstraint("rpe BETWEEN 0 AND 10", name="ck_detalle_entrenamiento_rpe"),
        CheckConstraint(
            "descanso_real >= 0", name="ck_detalle_entrenamiento_descanso"
        ),
        Index(
            "idx_detalle_entrenamiento_entrenamiento", "id_entrenamiento"
        ),
        Index("idx_detalle_entrenamiento_ejercicio", "id_ejercicio"),
    )

    id_detalle_entrenamiento: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_entrenamiento: Mapped[int] = mapped_column(
        ForeignKey("entrenamiento.id_entrenamiento", ondelete="CASCADE"),
        nullable=False,
    )
    id_ejercicio: Mapped[int] = mapped_column(
        ForeignKey("ejercicio.id_ejercicio", ondelete="RESTRICT"), nullable=False
    )
    series_real: Mapped[Optional[int]] = mapped_column(SmallInteger)
    reps_real: Mapped[Optional[int]] = mapped_column(SmallInteger)
    carga_real: Mapped[Optional[Decimal]] = mapped_column(Numeric(7, 2))
    rpe: Mapped[Optional[Decimal]] = mapped_column(Numeric(3, 1))
    descanso_real: Mapped[Optional[int]] = mapped_column(SmallInteger)

    entrenamiento: Mapped[Entrenamiento] = relationship(back_populates="detalles")
    ejercicio: Mapped[Ejercicio] = relationship(
        back_populates="detalles_entrenamiento"
    )
    series: Mapped[list[SerieEntrenamiento]] = relationship(
        back_populates="detalle",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SerieEntrenamiento.numero_serie",
    )


class SerieEntrenamiento(Base):
    __tablename__ = "serie_entrenamiento"
    __table_args__ = (
        UniqueConstraint(
            "id_detalle_entrenamiento",
            "numero_serie",
            name="uq_serie_detalle_numero",
        ),
        CheckConstraint("numero_serie > 0", name="ck_serie_numero"),
        CheckConstraint("reps >= 0", name="ck_serie_reps"),
        CheckConstraint("carga >= 0", name="ck_serie_carga"),
        CheckConstraint("rpe BETWEEN 0 AND 10", name="ck_serie_rpe"),
        CheckConstraint("descanso >= 0", name="ck_serie_descanso"),
        Index("idx_serie_detalle", "id_detalle_entrenamiento"),
    )

    id_serie: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_detalle_entrenamiento: Mapped[int] = mapped_column(
        ForeignKey("detalle_entrenamiento.id_detalle_entrenamiento", ondelete="CASCADE"),
        nullable=False,
    )
    numero_serie: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    reps: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    carga: Mapped[Optional[Decimal]] = mapped_column(Numeric(7, 2))
    rpe: Mapped[Optional[Decimal]] = mapped_column(Numeric(3, 1))
    descanso: Mapped[Optional[int]] = mapped_column(SmallInteger)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    detalle: Mapped[DetalleEntrenamiento] = relationship(back_populates="series")


class AnalisisTecnica(Base):
    __tablename__ = "analisis_tecnica"
    __table_args__ = (
        CheckConstraint(
            "score_tecnica BETWEEN 0 AND 100", name="ck_analisis_score"
        ),
        CheckConstraint(
            "confianza BETWEEN 0 AND 100", name="ck_analisis_confianza"
        ),
        Index("idx_analisis_entrenamiento", "id_entrenamiento"),
        Index("idx_analisis_ejercicio", "id_ejercicio"),
    )

    id_analisis: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_entrenamiento: Mapped[int] = mapped_column(
        ForeignKey("entrenamiento.id_entrenamiento", ondelete="CASCADE"),
        nullable=False,
    )
    id_ejercicio: Mapped[int] = mapped_column(
        ForeignKey("ejercicio.id_ejercicio", ondelete="RESTRICT"), nullable=False
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    score_tecnica: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    confianza: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    errores_detectados: Mapped[Optional[str]] = mapped_column(Text)
    recomendacion: Mapped[Optional[str]] = mapped_column(Text)

    entrenamiento: Mapped[Entrenamiento] = relationship()
    ejercicio: Mapped[Ejercicio] = relationship(back_populates="analisis")


class SesionUsuario(Base):
    """Sesion opaca de autenticacion.

    El token real viaja solo en una cookie HttpOnly. En la base de datos se
    guarda su SHA-256, igual que el hash del token CSRF de la sesion.
    """

    __tablename__ = "sesion_usuario"
    __table_args__ = (
        Index("idx_sesion_usuario", "id_usuario"),
        Index("idx_sesion_expira", "expira_en"),
    )

    id_sesion: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuario.id_usuario", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expira_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revocado_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    usuario: Mapped[Usuario] = relationship(back_populates="sesiones")


# Índice funcional para que la resolución del catálogo no duplique ejercicios
# por mayúsculas o espacios. Se declara después de definir la tabla.
Index(
    "uq_ejercicio_nombre_norm",
    func.lower(func.btrim(Ejercicio.nombre)),
    unique=True,
)
