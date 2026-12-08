import React, { useEffect, useRef, useState } from 'react'
import { BrainCircuit, CalendarDays, CheckCircle2, Clock3, Database, Dumbbell, Loader2, Play, RefreshCw, ShieldAlert, Sparkles, Upload, WandSparkles, X } from 'lucide-react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Badge, Button, Card } from '../components/UI'
import { useApp } from '../context/AppContext'
import { api } from '../services/api'

const asNumber = (value, fallback) => {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : fallback
}

const normalizeExercise = (exercise, index) => {
  return {
    // Gemini no conoce los IDs numéricos de PostgreSQL. Se envía null y el
    // backend resuelve por nombre normalizado; así nunca se reutiliza por
    // accidente un ID del catálogo que pertenezca a otro ejercicio.
    id_ejercicio: null,
    orden: asNumber(exercise?.orden, index + 1),
    nombre: String(exercise?.nombre || '').trim(),
    grupo_muscular: exercise?.grupo_muscular || 'Grupo muscular no especificado',
    nivel: exercise?.nivel || null,
    tipo_equipo: exercise?.tipo_equipo || null,
    series: asNumber(exercise?.series, 3),
    reps_objetivo: asNumber(exercise?.reps_objetivo, 8),
    carga_objetivo: Math.max(0, asNumber(exercise?.carga_objetivo, 0)),
    unidad: exercise?.unidad || 'kg',
    rir_objetivo: asNumber(exercise?.rir_objetivo, 2),
    descanso: asNumber(exercise?.descanso, 60),
    icon: exercise?.icon || '🏋️'
  }
}

const buildPayload = (source, user) => ({
  nombre: source.nombre,
  sesion_hoy: source.sesion_hoy || source.nombre,
  objetivo: source.objetivo || user?.objetivo_principal || null,
  semana_actual: asNumber(source.semana_actual, 1),
  semanas_total: asNumber(source.semanas_total, 8),
  estado: 'Activa',
  source: 'gemini',
  ejercicios: source.ejercicios.map(normalizeExercise)
})

const requiredText = (value, label) => {
  if (typeof value !== 'string' || !value.trim()) throw new Error(`Falta ${label}.`)
  return value.trim()
}

const boundedInt = (value, min, max, fallback, label) => {
  if (value === undefined || value === null || value === '') return fallback
  const parsed = Number(value)
  if (!Number.isFinite(parsed) || parsed < min || parsed > max) {
    throw new Error(`${label} debe estar entre ${min} y ${max}.`)
  }
  return Math.round(parsed)
}

const validateLocalRoutine = (raw) => {
  if (!raw || typeof raw !== 'object') throw new Error('El dato local no es una rutina válida.')
  const nombre = requiredText(raw.nombre, 'el nombre de la rutina')
  if (!Array.isArray(raw.ejercicios) || !raw.ejercicios.length) {
    throw new Error('La rutina local no contiene ejercicios.')
  }
  const ejercicios = raw.ejercicios.map((exercise, index) => {
    const exerciseName = requiredText(exercise?.nombre, `el nombre del ejercicio ${index + 1}`)
    return {
      // Se importa por nombre: un ID guardado en el navegador podría no existir
      // en el catálogo real o apuntar a otro ejercicio.
      id_ejercicio: null,
      nombre: exerciseName,
      grupo_muscular: String(exercise?.grupo_muscular || 'General').slice(0, 80),
      nivel: exercise?.nivel ? String(exercise.nivel).slice(0, 30) : null,
      tipo_equipo: exercise?.tipo_equipo ? String(exercise.tipo_equipo).slice(0, 80) : null,
      orden: boundedInt(exercise?.orden, 1, 100, index + 1, `El orden del ejercicio ${index + 1}`),
      series: boundedInt(exercise?.series, 1, 50, 3, `Las series del ejercicio ${index + 1}`),
      reps_objetivo: boundedInt(exercise?.reps_objetivo, 1, 500, 8, `Las repeticiones del ejercicio ${index + 1}`),
      carga_objetivo: Math.max(0, asNumber(exercise?.carga_objetivo, 0)),
      unidad: String(exercise?.unidad || 'kg').slice(0, 30),
      rir_objetivo: boundedInt(exercise?.rir_objetivo, 0, 10, 2, `El RIR del ejercicio ${index + 1}`),
      descanso: boundedInt(exercise?.descanso, 0, 3600, 60, `El descanso del ejercicio ${index + 1}`)
    }
  })
  return {
    nombre,
    sesion_hoy: String(raw.sesion_hoy || nombre).slice(0, 120),
    objetivo: raw.objetivo ? String(raw.objetivo).slice(0, 100) : null,
    semana_actual: boundedInt(raw.semana_actual, 1, 520, 1, 'La semana actual'),
    semanas_total: boundedInt(raw.semanas_total, 1, 520, 8, 'El total de semanas'),
    ejercicios
  }
}

export default function Plan() {
  const { user, routine, setRoutine, dataMode, dataLoading, dataError, routines, refreshPersonalData } = useApp()
  const nav = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const autoStarted = useRef(false)
  const [loading, setLoading] = useState(false)
  const [msg, setMsg] = useState(null)
  const [importCandidate, setImportCandidate] = useState(null)
  const [importMsg, setImportMsg] = useState(null)
  const [importing, setImporting] = useState(false)
  const [importHidden, setImportHidden] = useState(false)

  useEffect(() => {
    if (dataMode !== 'real' || importHidden) {
      setImportCandidate(null)
      return
    }
    let stored = null
    try { stored = JSON.parse(localStorage.getItem('sf_routine')) } catch { stored = null }
    if (!stored) {
      setImportCandidate(null)
      return
    }
    try {
      setImportCandidate({ ...validateLocalRoutine(stored), error: null })
    } catch (error) {
      setImportCandidate({ error: error.message, nombre: stored?.nombre || 'Rutina local', ejercicios: [] })
    }
  }, [dataMode, importHidden])

  const generate = async () => {
    setLoading(true)
    setMsg(null)
    try {
      const data = await api.generateRoutine({ profile: user, current_routine: routine })
      if (Array.isArray(data?.routine?.ejercicios) && data.routine.ejercicios.length) {
        const normalized = data.routine.ejercicios.map(normalizeExercise)
        if (normalized.some((exercise) => !exercise.nombre)) {
          setMsg({ source: 'error', text: 'Gemini devolvió un ejercicio sin nombre. Se conserva la rutina actual.' })
          return
        }

        if (dataMode === 'real') {
          try {
            const saved = await api.createRoutine(buildPayload(data.routine, user))
            setRoutine(saved)
            await refreshPersonalData()
            setMsg({
              source: 'gemini',
              text: `Nueva versión ${saved.version} validada y guardada en PostgreSQL. La versión anterior quedó archivada.`
            })
          } catch (error) {
            setMsg({
              source: 'error',
              text: `Gemini generó una propuesta, pero no se pudo guardar en PostgreSQL: ${error?.message || 'error desconocido'}. Se conserva la rutina anterior.`
            })
          }
        } else {
          setRoutine({
            ...routine,
            ...data.routine,
            nombre: data.routine.nombre || routine.nombre,
            sesion_hoy: data.routine.sesion_hoy || routine.sesion_hoy,
            ejercicios: normalized,
            version: (routine.version || 0) + 1
          })
          setMsg({
            source: 'gemini',
            text: 'Nueva versión generada por Gemini y validada por el backend. Se guardó en este navegador (modo demo).'
          })
        }
      } else {
        setMsg({
          source: data?.source || 'fallback',
          text: data?.message || 'El backend no devolvió una rutina nueva. Se conserva la rutina actual.'
        })
      }
    } catch {
      setMsg({
        source: 'offline',
        text: 'No se pudo contactar con el backend. Se conserva la rutina actual sin cambios.'
      })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (searchParams.get('generar') !== '1' || autoStarted.current) return
    autoStarted.current = true
    generate()
    const next = new URLSearchParams(searchParams)
    next.delete('generar')
    setSearchParams(next, { replace: true })
    // Se ejecuta una sola vez al llegar desde Perfil con ?generar=1.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams])

  const importLocalRoutine = async () => {
    if (!importCandidate || importCandidate.error) return
    setImporting(true)
    setImportMsg(null)
    try {
      const saved = await api.createRoutine({ ...importCandidate, source: 'local-import' })
      // El origen solo se elimina después de que PostgreSQL confirma el guardado.
      localStorage.removeItem('sf_routine')
      setImportCandidate(null)
      setRoutine(saved)
      await refreshPersonalData()
      setImportMsg({ tone: 'ok', text: `Rutina "${saved.nombre}" importada y guardada en PostgreSQL.` })
    } catch (error) {
      setImportMsg({
        tone: 'error',
        text: `No se pudo importar: ${error?.message || 'error desconocido'}. Los datos locales se conservan intactos.`
      })
    } finally {
      setImporting(false)
    }
  }

  const cancelImport = () => {
    setImportHidden(true)
    setImportMsg({ tone: 'info', text: 'Importación cancelada. Los datos locales no se modificaron.' })
  }

  const exercises = routine.ejercicios || []
  const totalSeries = exercises.reduce((sum, exercise) => sum + asNumber(exercise.series, 0), 0)
  const sourceLabel = msg?.source === 'gemini'
    ? 'GEMINI · POSTGRESQL'
    : msg?.source === 'error'
      ? 'ERROR'
      : msg?.source === 'offline'
        ? 'SIN BACKEND'
        : 'MODO RESPALDO'
  const duplicate = importCandidate && !importCandidate.error
    ? routines.some((item) => item.nombre === importCandidate.nombre && (item.ejercicios?.length || 0) === importCandidate.ejercicios.length)
    : false

  return <div className="page">
    <div className="page-head"><div><Badge>PLAN ACTIVO</Badge><h1>Mi Plan de Entrenamiento</h1><p>Rutina personalizada a partir de tu perfil y disponibilidad.</p></div><div className="head-actions"><Button variant="ai" onClick={generate} disabled={loading}>{loading?<RefreshCw className="spin" size={17}/>:<WandSparkles size={17}/>} {loading?'Generando...':'Generar nueva versión con IA'}</Button><Button onClick={()=>nav('/entrenamiento')} disabled={!exercises.length}><Play size={17}/> Iniciar entrenamiento</Button></div></div>

    {msg&&<div className="notice"><BrainCircuit size={16}/><Badge tone={msg.source==='gemini'?'cyan':'primary'}>{sourceLabel}</Badge><span>{msg.text}</span></div>}
    {dataError&&<div className="notice"><ShieldAlert size={16}/><Badge>POSTGRESQL</Badge><span>{dataError}</span></div>}
    {dataLoading&&<div className="notice"><Loader2 className="spin" size={16}/>Cargando rutinas guardadas en PostgreSQL…</div>}

    {importCandidate && <Card className="import-card">
      <div className="section-title"><Upload/><h3>Rutina local detectada</h3><Badge tone="cyan">IMPORTACIÓN EXPLÍCITA</Badge></div>
      {importCandidate.error
        ? <p>El dato local no se puede importar: {importCandidate.error} No se ha modificado nada.</p>
        : <>
          <p>Se encontró <b>{importCandidate.nombre}</b> con {importCandidate.ejercicios.length} ejercicios en este navegador. Nada se enviará a PostgreSQL hasta que lo confirmes.</p>
          <ul className="import-preview">{importCandidate.ejercicios.slice(0, 6).map((exercise) => <li key={`${exercise.nombre}-${exercise.orden}`}>{exercise.orden}. {exercise.nombre} · {exercise.series}×{exercise.reps_objetivo}</li>)}</ul>
          {duplicate && <p className="import-warning">Ya existe una rutina con el mismo nombre y número de ejercicios. Para evitar duplicados, la importación está deshabilitada.</p>}
        </>}
      {importMsg && <div className="notice"><span>{importMsg.text}</span></div>}
      <div className="workout-actions">
        {!importCandidate.error && <Button onClick={importLocalRoutine} disabled={importing || duplicate}>{importing?<Loader2 className="spin" size={17}/>:<Database size={17}/>} {importing?'Importando…':'Importar a PostgreSQL'}</Button>}
        <Button variant="ghost" onClick={cancelImport}><X size={17}/> Ahora no</Button>
      </div>
    </Card>}
    {importMsg && !importCandidate && <div className="notice"><span>{importMsg.text}</span></div>}

    {!exercises.length
      ? <Card className="empty-state"><Dumbbell size={28}/><b>Sin rutina activa en PostgreSQL</b><p>Genera una nueva versión con Gemini o importa una rutina local. El historial y las métricas empezarán a calcularse con tus primeros entrenamientos.</p><Button variant="ai" onClick={generate} disabled={loading}><WandSparkles size={17}/> Generar rutina con IA</Button></Card>
      : <>
        <div className="plan-summary">
          <Card><span>RUTINA</span><b>{routine.nombre}</b><small>Versión {routine.version} · {routine.estado}</small></Card>
          <Card><span>OBJETIVO</span><b>{routine.objetivo || user.objetivo_principal}</b><small>{user.nivel_condicion}</small></Card>
          <Card><span>FRECUENCIA</span><b>{user.frecuencia_semana} días</b><small>por semana</small></Card>
          <Card><span>SESIÓN</span><b>{user.tiempo_sesion} min</b><small>tiempo disponible</small></Card>
          <Card><span>EQUIPAMIENTO</span><b>{user.equipamiento || 'No definido'}</b><small>según tu perfil</small></Card>
        </div>
        <Card className="plan-session-head"><div><span className="round-icon small"><Dumbbell/></span><div><h2>Sesión de Hoy: {routine.sesion_hoy}</h2><p>{totalSeries} series totales · {exercises.length} ejercicios · Semana {routine.semana_actual}</p></div></div><Badge tone="cyan"><Sparkles size={14}/> VERSIÓN ACTIVA</Badge></Card>
        <div className="plan-list">{exercises.map((ex, index)=><Card className="plan-exercise" key={`${ex.id_ejercicio ?? ex.nombre}-${index}`}><div className="plan-num">{ex.orden}</div><div className="plan-ex-copy"><b>{ex.nombre}</b><span>{ex.grupo_muscular}</span><small><Clock3 size={13}/> Descanso {ex.descanso}s</small></div><div className="plan-values"><div><b>{ex.series}</b><span>series</span></div><div><b>{ex.reps_objetivo}</b><span>reps objetivo</span></div><div><b>{ex.carga_objetivo}</b><span>{ex.unidad}</span></div><div><b>{ex.rir_objetivo}</b><span>RIR</span></div></div></Card>)}</div>
        <Card className="plan-footer"><CheckCircle2/><span>{dataMode==='demo' ? 'La rutina activa se guarda solo en este navegador. Si Gemini responde, la propuesta se valida antes de aplicarse; si no, se conserva la versión actual.' : 'La rutina activa está guardada en PostgreSQL. Cada nueva versión archiva la anterior y conserva el historial de entrenamientos.'}</span></Card>
      </>}
  </div>
}
