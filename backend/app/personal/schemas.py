"""Esquemas Pydantic de rutinas, entrenamientos y progreso personal."""
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class RoutineExerciseInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id_ejercicio: Optional[int] = None
    nombre: str = Field(min_length=1, max_length=120)
    grupo_muscular: Optional[str] = Field(default=None, max_length=80)
    nivel: Optional[str] = Field(default=None, max_length=30)
    tipo_equipo: Optional[str] = Field(default=None, max_length=80)
    dia_semana: Optional[int] = Field(default=None, ge=1, le=7)
    orden: int = Field(ge=1, le=100)
    series: int = Field(ge=1, le=50)
    reps_objetivo: int = Field(ge=1, le=500)
    carga_objetivo: Decimal = Field(default=Decimal("0"), ge=0, le=99999)
    unidad: str = Field(default="kg", max_length=30)
    rir_objetivo: int = Field(default=2, ge=0, le=10)
    descanso: int = Field(default=60, ge=0, le=3600)


class RoutineCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nombre: str = Field(min_length=1, max_length=120)
    sesion_hoy: Optional[str] = Field(default=None, max_length=120)
    objetivo: Optional[str] = Field(default=None, max_length=100)
    semana_actual: int = Field(default=1, ge=1, le=520)
    semanas_total: int = Field(default=1, ge=1, le=520)
    estado: str = Field(default="Activa", max_length=20)
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    source: Optional[str] = Field(default=None, max_length=30)
    ejercicios: list[RoutineExerciseInput] = Field(min_length=1, max_length=60)


class RoutineUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nombre: Optional[str] = Field(default=None, min_length=1, max_length=120)
    sesion_hoy: Optional[str] = Field(default=None, max_length=120)
    objetivo: Optional[str] = Field(default=None, max_length=100)
    semana_actual: Optional[int] = Field(default=None, ge=1, le=520)
    semanas_total: Optional[int] = Field(default=None, ge=1, le=520)
    estado: Optional[str] = Field(default=None, max_length=20)
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    ejercicios: Optional[list[RoutineExerciseInput]] = Field(
        default=None, min_length=1, max_length=60
    )


class WorkoutSetInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    numero_serie: Optional[int] = Field(default=None, ge=1, le=100)
    reps: int = Field(ge=0, le=1000)
    carga: Decimal = Field(default=Decimal("0"), ge=0, le=99999)
    rpe: Optional[Decimal] = Field(default=None, ge=0, le=10)
    descanso: Optional[int] = Field(default=None, ge=0, le=3600)


class WorkoutExerciseInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id_ejercicio: int = Field(ge=1)
    series_real: int = Field(default=0, ge=0, le=100)
    reps_real: int = Field(default=0, ge=0, le=1000)
    carga_real: Decimal = Field(default=Decimal("0"), ge=0, le=99999)
    rpe: Optional[Decimal] = Field(default=None, ge=0, le=10)
    descanso_real: Optional[int] = Field(default=None, ge=0, le=3600)
    series: list[WorkoutSetInput] = Field(default_factory=list, max_length=100)


class WorkoutCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id_rutina: Optional[int] = Field(default=None, ge=1)
    client_request_id: Optional[str] = Field(default=None, min_length=8, max_length=64)
    fecha: Optional[datetime] = None
    duracion_real: int = Field(default=0, ge=0, le=1440)
    estado: str = Field(default="Completado", max_length=20)
    ejercicios: list[WorkoutExerciseInput] = Field(min_length=1, max_length=60)


class ExerciseResponse(BaseModel):
    id_ejercicio: int
    nombre: str
    grupo_muscular: str
    nivel: str
    tipo_equipo: Optional[str] = None


class RoutineDetailResponse(BaseModel):
    id_ejercicio: int
    nombre: str
    grupo_muscular: str
    orden: Optional[int] = None
    dia_semana: Optional[int] = None
    series: Optional[int] = None
    reps_objetivo: Optional[int] = None
    carga_objetivo: Optional[float] = None
    unidad: Optional[str] = None
    rir_objetivo: Optional[int] = None
    descanso: Optional[int] = None


class RoutineResponse(BaseModel):
    id_rutina: int
    nombre: str
    version: int
    estado: str
    sesion_hoy: Optional[str] = None
    semana_actual: int = 1
    semanas_total: int = 1
    objetivo: Optional[str] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    creado_en: Optional[datetime] = None
    ejercicios: list[RoutineDetailResponse]


class WorkoutSetResponse(BaseModel):
    numero_serie: int
    reps: int
    carga: Optional[float] = None
    rpe: Optional[float] = None
    descanso: Optional[int] = None


class WorkoutExerciseResponse(BaseModel):
    id_ejercicio: int
    nombre: str
    series_real: Optional[int] = None
    reps_real: Optional[int] = None
    carga_real: Optional[float] = None
    rpe: Optional[float] = None
    descanso_real: Optional[int] = None
    series: list[WorkoutSetResponse]


class WorkoutResponse(BaseModel):
    id_entrenamiento: int
    id_rutina: Optional[int] = None
    rutina_nombre: Optional[str] = None
    sesion_hoy: Optional[str] = None
    fecha: datetime
    duracion_real: int
    estado: str
    ejercicios_count: int
    rpe_promedio: Optional[float] = None
    volumen: Optional[float] = None
    ejercicios: list[WorkoutExerciseResponse]


class LoadPoint(BaseModel):
    fecha: date
    carga_promedio: float


class ProgressSummaryResponse(BaseModel):
    has_data: bool
    sesiones_totales: int
    sesiones_semana: int
    objetivo_semanal: Optional[int] = None
    cumplimiento_semanal: Optional[float] = None
    consistencia_4_semanas: Optional[float] = None
    duracion_total: int
    duracion_promedio: Optional[float] = None
    volumen_total: float
    volumen_semanal: float
    rpe_promedio: Optional[float] = None
    progreso_cargas_pct: Optional[float] = None
    evolucion_cargas: list[LoadPoint]
