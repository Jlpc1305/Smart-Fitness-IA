"""Esquemas Pydantic de autenticación y perfil."""
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    edad: Optional[int] = Field(default=None, ge=1, le=120)
    estatura: Optional[Decimal] = Field(default=None, gt=0, le=300)
    peso_actual: Optional[Decimal] = Field(default=None, gt=0, le=500)
    nivel_condicion: Optional[str] = Field(default=None, max_length=30)
    objetivo_principal: Optional[str] = Field(default=None, max_length=100)
    frecuencia_semana: Optional[int] = Field(default=None, ge=1, le=7)
    tiempo_sesion: Optional[int] = Field(default=None, ge=1, le=600)
    equipamiento: Optional[str] = Field(default=None, max_length=500)
    preferencias_ia: Optional[dict[str, Any]] = None
    remember: bool = True


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember: bool = True


class ProfileUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, min_length=2, max_length=120)
    edad: Optional[int] = Field(default=None, ge=1, le=120)
    estatura: Optional[Decimal] = Field(default=None, gt=0, le=300)
    peso_actual: Optional[Decimal] = Field(default=None, gt=0, le=500)
    nivel_condicion: Optional[str] = Field(default=None, max_length=30)
    objetivo_principal: Optional[str] = Field(default=None, max_length=100)
    frecuencia_semana: Optional[int] = Field(default=None, ge=1, le=7)
    tiempo_sesion: Optional[int] = Field(default=None, ge=1, le=600)
    equipamiento: Optional[str] = Field(default=None, max_length=500)
    preferencias_ia: Optional[dict[str, Any]] = None


class UserResponse(BaseModel):
    id_usuario: int
    nombre: str
    email: EmailStr
    fecha_registro: Optional[datetime] = None
    edad: Optional[int] = None
    estatura: Optional[Decimal] = None
    peso_actual: Optional[Decimal] = None
    nivel_condicion: Optional[str] = None
    objetivo_principal: Optional[str] = None
    frecuencia_semana: Optional[int] = None
    tiempo_sesion: Optional[int] = None
    equipamiento: Optional[str] = None
    preferencias_ia: Optional[dict[str, Any]] = None


class AuthResponse(BaseModel):
    user: UserResponse
    expires_at: Optional[datetime] = None
