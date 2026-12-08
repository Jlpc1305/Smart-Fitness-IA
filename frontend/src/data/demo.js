export const defaultUser = {
  id_usuario: 25,
  nombre: 'María González',
  email: 'maria.gonzalez@smartfitness.ai',
  edad: 28,
  estatura: 168,
  peso_actual: 62.4,
  nivel_condicion: 'Intermedio',
  objetivo_principal: 'Hipertrofia y Fuerza',
  frecuencia_semana: 4,
  tiempo_sesion: 60,
  equipamiento: 'Gimnasio comercial completo',
  preferencias_ia: {
    carga: true,
    descanso: true,
    nivel_asistencia: 'Activa'
  }
}

export const defaultRoutine = {
  id_rutina: 18,
  nombre: 'Hipertrofia y Fuerza – Torso/Pierna',
  version: 1,
  estado: 'Activa',
  semana_actual: 3,
  semanas_total: 8,
  objetivo: 'Hipertrofia y Fuerza',
  sesion_hoy: 'Torso & Empuje',
  ejercicios: [
    { id_ejercicio: 12, orden: 1, nombre: 'Press de Banca con Barra', grupo_muscular: 'Pecho mayor · tríceps', series: 4, reps_objetivo: 8, carga_objetivo: 50, unidad: 'kg', rir_objetivo: 2, descanso: 90, icon: '🏋️' },
    { id_ejercicio: 21, orden: 2, nombre: 'Press Militar con Mancuernas', grupo_muscular: 'Deltoides anterior y lateral', series: 3, reps_objetivo: 10, carga_objetivo: 14, unidad: 'kg c/u', rir_objetivo: 2, descanso: 75, icon: '💪' },
    { id_ejercicio: 34, orden: 3, nombre: 'Fondos en Paralelas', grupo_muscular: 'Tríceps y pectoral inferior', series: 3, reps_objetivo: 10, carga_objetivo: 0, unidad: 'corporal', rir_objetivo: 2, descanso: 60, icon: '⚡' },
    { id_ejercicio: 41, orden: 4, nombre: 'Elevaciones Laterales', grupo_muscular: 'Aislamiento deltoides lateral', series: 3, reps_objetivo: 12, carga_objetivo: 7, unidad: 'kg c/u', rir_objetivo: 2, descanso: 45, icon: '↗' }
  ]
}

export const defaultProgress = {
  sesiones_completadas: 3,
  sesiones_objetivo: 4,
  progreso_cargas: 4.5,
  consistencia: 92,
  cumplimiento: 75,
  volumen_semanal: 6240,
  rpe_promedio: 8.1,
  duracion_promedio: 57,
  tendencia: [42, 48, 51, 58, 64, 72, 78]
}

export const defaultRecommendation = {
  id_recomendacion: 17,
  tipo: 'Ajuste de Cargas y Calentamiento',
  confianza: 94.6,
  fecha: 'Hoy',
  aplicada: false,
  sugerencia: 'Tu última sesión de pierna registró un esfuerzo elevado (RPE 8.5) con cumplimiento del 100%. Para la sesión de hoy mantén las cargas programadas y añade 1 serie de aproximación específica en Press de Banca.'
}

export const workoutHistory = [
  { fecha: '07 Oct', sesion: 'Pierna · Fuerza', ejercicios: 5, duracion: 62, rpe: 8.5, estado: 'Completado', demo: true },
  { fecha: '05 Oct', sesion: 'Torso · Empuje', ejercicios: 4, duracion: 56, rpe: 7.7, estado: 'Completado', demo: true },
  { fecha: '03 Oct', sesion: 'Pierna · Volumen', ejercicios: 5, duracion: 58, rpe: 8.0, estado: 'Completado', demo: true },
  { fecha: '01 Oct', sesion: 'Torso · Tirón', ejercicios: 5, duracion: 54, rpe: 7.8, estado: 'Completado', demo: true }
]
