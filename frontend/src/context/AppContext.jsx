import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { defaultProgress, defaultRecommendation, defaultRoutine, defaultUser, workoutHistory } from '../data/demo'
import { api } from '../services/api'
import { useAuth } from './AuthContext'

const AppContext = createContext(null)

const EMPTY_ROUTINE = {
  id_rutina: null,
  nombre: 'Sin rutina activa',
  version: 0,
  estado: 'Sin rutina',
  semana_actual: 1,
  semanas_total: 1,
  objetivo: null,
  sesion_hoy: 'Sin sesión programada',
  ejercicios: []
}

const EMPTY_PROGRESS = {
  hasData: false,
  sesiones_completadas: 0,
  sesiones_objetivo: null,
  sesiones_totales: 0,
  duracion_total: 0,
  duracion_promedio: null,
  volumen_total: 0,
  volumen_semanal: 0,
  rpe_promedio: null,
  cumplimiento: null,
  consistencia: null,
  progreso_cargas: null,
  tendencia: []
}

const load = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback } catch { return fallback }
}

const todayLabel = () => new Intl.DateTimeFormat('es-ES', { day: '2-digit', month: 'short' }).format(new Date())

const formatDate = (value) => {
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? todayLabel() : new Intl.DateTimeFormat('es-ES', { day: '2-digit', month: 'short' }).format(parsed)
}

const requestId = () => {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `req-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
}

const mapWorkout = (item) => ({
  id_entrenamiento: item.id_entrenamiento,
  fecha: formatDate(item.fecha),
  fecha_iso: item.fecha,
  sesion: item.sesion_hoy || item.rutina_nombre || 'Sesión',
  rutina: item.rutina_nombre || null,
  ejercicios: item.ejercicios_count ?? 0,
  duracion: item.duracion_real ?? 0,
  rpe: item.rpe_promedio ?? null,
  volumen: item.volumen ?? 0,
  estado: item.estado,
  demo: false,
  detalle: item.ejercicios || []
})

// Traduce el resumen del backend a la forma que ya consumen las pantallas.
// Los valores nulos se conservan como nulos: nunca se convierten en 0 %.
const mapSummary = (summary) => {
  if (!summary) return EMPTY_PROGRESS
  const loads = Array.isArray(summary.evolucion_cargas) ? summary.evolucion_cargas : []
  return {
    hasData: Boolean(summary.has_data),
    sesiones_completadas: summary.sesiones_semana ?? 0,
    sesiones_objetivo: summary.objetivo_semanal ?? null,
    sesiones_totales: summary.sesiones_totales ?? 0,
    duracion_total: summary.duracion_total ?? 0,
    duracion_promedio: summary.duracion_promedio ?? null,
    volumen_total: summary.volumen_total ?? 0,
    volumen_semanal: summary.volumen_semanal ?? 0,
    rpe_promedio: summary.rpe_promedio ?? null,
    cumplimiento: summary.cumplimiento_semanal ?? null,
    consistencia: summary.consistencia_4_semanas ?? null,
    progreso_cargas: summary.progreso_cargas_pct ?? null,
    tendencia: loads.map((point) => Number(point.carga_promedio)).filter(Number.isFinite)
  }
}

const summarizeSets = (sets = []) => {
  const rows = sets.filter((set) => Number(set.reps) > 0)
  const reps = rows.reduce((sum, set) => sum + (Number(set.reps) || 0), 0)
  const volume = rows.reduce((sum, set) => sum + (Number(set.reps) || 0) * (Number(set.carga) || 0), 0)
  const rpes = rows.map((set) => Number(set.rpe)).filter((value) => Number.isFinite(value))
  const rests = rows.map((set) => Number(set.descanso)).filter((value) => Number.isFinite(value))
  return {
    series_real: sets.length,
    reps_real: rows.length ? Math.round(reps / rows.length) : 0,
    carga_real: reps > 0 ? Number((volume / reps).toFixed(2)) : 0,
    rpe: rpes.length ? Number((rpes.reduce((a, b) => a + b, 0) / rpes.length).toFixed(1)) : null,
    descanso_real: rests.length ? Math.round(rests.reduce((a, b) => a + b, 0) / rests.length) : null
  }
}

export function AppProvider({ children }) {
  const auth = useAuth()
  const isAuthenticated = auth.status === 'authenticated'
  const [user, setUserState] = useState(() => auth.user ?? load('sf_user', defaultUser))
  const [routine, setRoutineState] = useState(() => (isAuthenticated ? EMPTY_ROUTINE : load('sf_routine', defaultRoutine)))
  const [routines, setRoutines] = useState(() => (isAuthenticated ? [] : [load('sf_routine', defaultRoutine)]))
  const [progress, setProgress] = useState(isAuthenticated ? EMPTY_PROGRESS : defaultProgress)
  const [recommendation, setRecommendation] = useState(defaultRecommendation)
  const [history, setHistory] = useState(isAuthenticated ? [] : workoutHistory)
  const [sessionDraft, setSessionDraft] = useState(null)
  const [dataLoading, setDataLoading] = useState(isAuthenticated)
  const [dataError, setDataError] = useState('')
  const [savingWorkout, setSavingWorkout] = useState(false)

  const refreshPersonalData = useCallback(async () => {
    if (auth.status !== 'authenticated') return null
    setDataLoading(true)
    setDataError('')
    try {
      const [routineList, workoutList, summary] = await Promise.all([
        api.routines(),
        api.workouts(),
        api.progressSummary()
      ])
      const list = Array.isArray(routineList) ? routineList : []
      const active = list.find((item) => item.estado === 'Activa') || list[0] || EMPTY_ROUTINE
      setRoutines(list)
      setRoutineState(active)
      setHistory((Array.isArray(workoutList) ? workoutList : []).map(mapWorkout))
      setProgress(mapSummary(summary))
      return { routines: list, workouts: workoutList, summary }
    } catch (error) {
      if (error?.status !== 401) {
        setDataError(error?.message || 'No se pudieron cargar tus datos personales.')
      }
      return null
    } finally {
      setDataLoading(false)
    }
  }, [auth.status])

  useEffect(() => {
    if (auth.status === 'authenticated') {
      localStorage.removeItem('sf_user')
      if (auth.user) setUserState(auth.user)
    } else if (auth.status === 'demo') {
      const stored = load('sf_routine', defaultRoutine)
      setUserState(defaultUser)
      setRoutineState(stored)
      setRoutines([stored])
      setProgress(defaultProgress)
      setHistory(workoutHistory)
      setDataError('')
      setDataLoading(false)
    } else if (auth.status === 'guest') {
      setUserState(defaultUser)
    }
  }, [auth.status, auth.user])

  useEffect(() => {
    if (auth.status !== 'authenticated') return
    // Evita mostrar durante un instante datos de demostración dentro de una
    // sesión real mientras llega la respuesta de PostgreSQL.
    setRoutineState(EMPTY_ROUTINE)
    setHistory([])
    setProgress(EMPTY_PROGRESS)
    refreshPersonalData()
  }, [auth.status, refreshPersonalData])

  const setUser = useCallback((next) => {
    setUserState(next)
    if (auth.status === 'authenticated') localStorage.removeItem('sf_user')
    else localStorage.setItem('sf_user', JSON.stringify(next))
  }, [auth.status])

  const setRoutine = useCallback((next) => {
    setRoutineState(next)
    if (auth.status === 'authenticated') {
      // En sesión real la rutina solo se persiste mediante la API; este setter
      // refleja la respuesta ya confirmada por el backend.
      setRoutines((current) => {
        const rest = current.filter((item) => item.id_rutina !== next?.id_rutina)
        return [next, ...rest]
      })
    } else {
      localStorage.setItem('sf_routine', JSON.stringify(next))
      setRoutines([next])
    }
  }, [auth.status])

  const applyRecommendation = () => setRecommendation((r) => ({ ...r, aplicada: true }))

  const finishWorkout = async (rows = [], duration = 0, options = {}) => {
    const performed = rows.filter((row) => row?.done)
    if (!performed.length) return false

    const minutes = Math.max(1, Math.round(Number(duration) || 0))

    if (auth.status !== 'authenticated') {
      const avg = performed.reduce((sum, row) => sum + Number(row.rpe || 0), 0) / performed.length
      const newItem = {
        fecha: todayLabel(),
        sesion: routine.sesion_hoy || 'Sesión',
        ejercicios: performed.length,
        duracion: minutes,
        rpe: Number(avg.toFixed(1)),
        estado: 'Completado',
        demo: true
      }

      setHistory((current) => [newItem, ...current])
      setProgress((current) => {
        const target = Number(current.sesiones_objetivo) || 0
        const completed = Number(current.sesiones_completadas) || 0
        return {
          ...current,
          sesiones_completadas: target ? Math.min(target, completed + 1) : completed + 1,
          cumplimiento: rows.length ? Math.round((performed.length / rows.length) * 100) : 0
        }
      })
      setSessionDraft(null)
      return { demo: true, ...newItem }
    }

    if (!routine?.id_rutina) {
      throw new Error('No hay una rutina activa guardada en PostgreSQL. Genera o importa una rutina antes de registrar la sesión.')
    }

    const payload = {
      id_rutina: routine.id_rutina,
      client_request_id: options.clientRequestId || requestId(),
      duracion_real: minutes,
      estado: 'Completado',
      ejercicios: performed.map((row) => {
        const sets = Array.isArray(row.sets) && row.sets.length
          ? row.sets.map((set, index) => ({
            numero_serie: index + 1,
            reps: Number(set.reps) || 0,
            carga: Number(set.carga) || 0,
            rpe: set.rpe === '' || set.rpe === null || set.rpe === undefined ? null : Number(set.rpe),
            descanso: set.descanso === '' || set.descanso === null || set.descanso === undefined ? null : Number(set.descanso)
          }))
          : []
        const aggregate = summarizeSets(row.sets || [])
        const hasSets = sets.length > 0
        return {
          id_ejercicio: Number(row.id_ejercicio),
          // Si hay series individuales, el agregado se deriva de ellas para
          // que no quede desactualizado si el usuario editó una serie.
          series_real: hasSets ? aggregate.series_real : (Number(row.series_real) || 0),
          reps_real: hasSets ? aggregate.reps_real : (Number(row.reps_real) || 0),
          carga_real: hasSets ? aggregate.carga_real : (Number(row.carga_real) || 0),
          rpe: hasSets
            ? aggregate.rpe
            : (row.rpe === '' || row.rpe === null || row.rpe === undefined ? null : Number(row.rpe)),
          descanso_real: hasSets
            ? aggregate.descanso_real
            : (row.descanso_real === '' || row.descanso_real === null || row.descanso_real === undefined
              ? null
              : Number(row.descanso_real)),
          series: sets
        }
      })
    }

    setSavingWorkout(true)
    try {
      const saved = await api.createWorkout(payload)
      await refreshPersonalData()
      setSessionDraft(null)
      return saved
    } finally {
      setSavingWorkout(false)
    }
  }

  const dataMode = isAuthenticated ? 'real' : 'demo'
  const dataModeReason = dataMode === 'demo'
    ? 'Sesión de demostración: perfil, rutina e historial se guardan solo en este navegador; PostgreSQL no se modifica.'
    : 'Sesión autenticada: perfil, rutinas, entrenamientos y progreso se leen y guardan en PostgreSQL.'

  const value = useMemo(() => ({
    user,
    setUser,
    routines,
    routine,
    setRoutine,
    progress,
    setProgress,
    recommendation,
    setRecommendation,
    applyRecommendation,
    history,
    sessionDraft,
    setSessionDraft,
    finishWorkout,
    dataMode,
    dataModeReason,
    dataLoading,
    dataError,
    refreshPersonalData,
    savingWorkout
  }), [user, setUser, routines, routine, setRoutine, progress, recommendation, history, sessionDraft, dataMode, dataModeReason, dataLoading, dataError, refreshPersonalData, savingWorkout])

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export const useApp = () => useContext(AppContext)
