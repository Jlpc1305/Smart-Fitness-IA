import React, { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, ChevronRight, Clock3, Dumbbell, Loader2, Pause, Play, Plus, Save, ScanLine, TimerReset, Trash2 } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Badge, Button, Card } from '../components/UI'
import { useApp } from '../context/AppContext'

const newRequestId = () => {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  return `req-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
}

const buildSets = (exercise) => Array.from(
  { length: Math.max(1, Number(exercise.series) || 1) },
  (_, index) => ({
    numero_serie: index + 1,
    reps: Number(exercise.reps_objetivo) || 0,
    carga: Number(exercise.carga_objetivo) || 0,
    rpe: '',
    descanso: Number(exercise.descanso) || 0
  })
)

const buildRow = (exercise) => ({
  id_ejercicio: exercise.id_ejercicio,
  nombre: exercise.nombre,
  sets: buildSets(exercise),
  done: false
})

const buildRows = (routine, savedRows = []) => (routine.ejercicios || []).map((exercise, index) => {
  const saved = savedRows.find((row) => row.id_ejercicio === exercise.id_ejercicio)
  return saved ? { ...buildRow(exercise), ...saved } : buildRow(exercise, index)
})

const summarizeSets = (sets = []) => {
  const rows = sets.filter((set) => Number(set.reps) > 0)
  const reps = rows.reduce((sum, set) => sum + (Number(set.reps) || 0), 0)
  const volume = rows.reduce((sum, set) => sum + (Number(set.reps) || 0) * (Number(set.carga) || 0), 0)
  const rpes = rows.map((set) => Number(set.rpe)).filter((value) => Number.isFinite(value))
  return {
    series_real: sets.length,
    reps_real: rows.length ? Math.round(reps / rows.length) : 0,
    carga_real: reps > 0 ? Number((volume / reps).toFixed(2)) : 0,
    rpe: rpes.length ? Number((rpes.reduce((a, b) => a + b, 0) / rpes.length).toFixed(1)) : null
  }
}

function formatDuration(seconds) {
  const hours = String(Math.floor(seconds / 3600)).padStart(2, '0')
  const minutes = String(Math.floor((seconds % 3600) / 60)).padStart(2, '0')
  const rest = String(seconds % 60).padStart(2, '0')
  return `${hours}:${minutes}:${rest}`
}

export default function Workout() {
  const { routine, finishWorkout, sessionDraft, setSessionDraft, dataMode, dataLoading, savingWorkout } = useApp()
  const nav = useNavigate()
  const routineKey = `${routine.id_rutina ?? routine.nombre ?? 'rutina'}:${routine.version ?? 1}`
  const draft = sessionDraft?.routineKey === routineKey ? sessionDraft : null

  const [requestKey] = useState(() => draft?.clientRequestId || newRequestId())
  const [rows, setRows] = useState(() => buildRows(routine, draft?.rows || []))
  const [current, setCurrent] = useState(() => {
    const maxIndex = Math.max(0, (routine.ejercicios || []).length - 1)
    return Math.min(draft?.current ?? 0, maxIndex)
  })
  const [running, setRunning] = useState(true)
  const [elapsed, setElapsed] = useState(0)
  const [notice, setNotice] = useState('')
  const [finished, setFinished] = useState(false)
  const [finishing, setFinishing] = useState(false)

  useEffect(() => {
    if (!running) return undefined
    const timer = setInterval(() => setElapsed((value) => value + 1), 1000)
    return () => clearInterval(timer)
  }, [running])

  useEffect(() => {
    if (finished) return
    setSessionDraft({ routineKey, rows, current, clientRequestId: requestKey })
  }, [routineKey, rows, current, requestKey, finished, setSessionDraft])

  // La rutina real llega de forma asíncrona. Si el componente se montó con la
  // rutina vacía, hay que crear las filas cuando lleguen los ejercicios para
  // que la edición de series no se pierda sobre un arreglo vacío.
  useEffect(() => {
    const routineExercises = routine.ejercicios || []
    setRows((currentRows) => {
      if (!routineExercises.length) return currentRows.length ? [] : currentRows
      const same = currentRows.length === routineExercises.length
        && routineExercises.every((exercise, index) => (
          String(exercise.id_ejercicio ?? exercise.nombre)
          === String(currentRows[index]?.id_ejercicio ?? currentRows[index]?.nombre)
        ))
      if (same) return currentRows
      return buildRows(routine, draft?.rows || [])
    })
  }, [routine, draft])

  const exercises = routine.ejercicios || []
  const activeIndex = Math.min(current, Math.max(0, exercises.length - 1))
  const activeExercise = exercises[activeIndex]
  const activeRow = rows[activeIndex] || (activeExercise ? buildRow(activeExercise) : null)
  const done = rows.filter((row) => row.done).length
  const pct = rows.length ? Math.round((done / rows.length) * 100) : 0
  const totalSets = useMemo(() => rows.reduce((sum, row) => sum + (row.sets?.length || 0), 0), [rows])

  if (dataLoading && !exercises.length) {
    return (
      <div className="page">
        <div className="notice"><Loader2 className="spin" size={16} />Cargando tu rutina desde PostgreSQL…</div>
      </div>
    )
  }

  if (!exercises.length) {
    return (
      <div className="page">
        <Card className="empty-state">
          <Dumbbell size={28} />
          <b>No hay una rutina activa con ejercicios</b>
          <p>Genera una nueva versión con IA o importa una rutina local antes de iniciar un entrenamiento.</p>
          <Button onClick={() => nav('/plan')}>Ir a Mi Plan</Button>
        </Card>
      </div>
    )
  }

  const updateSet = (index, key, value) => setRows((currentRows) => currentRows.map((row, rowIndex) => {
    if (rowIndex !== activeIndex) return row
    return {
      ...row,
      sets: row.sets.map((set, setIndex) => (setIndex === index ? { ...set, [key]: value } : set))
    }
  }))

  const addSet = () => setRows((currentRows) => currentRows.map((row, rowIndex) => {
    if (rowIndex !== activeIndex) return row
    const last = row.sets[row.sets.length - 1] || {}
    return {
      ...row,
      sets: [
        ...row.sets,
        {
          numero_serie: row.sets.length + 1,
          reps: Number(last.reps) || Number(activeExercise.reps_objetivo) || 0,
          carga: Number(last.carga) || Number(activeExercise.carga_objetivo) || 0,
          rpe: '',
          descanso: Number(last.descanso) || Number(activeExercise.descanso) || 0
        }
      ]
    }
  }))

  const removeSet = (index) => setRows((currentRows) => currentRows.map((row, rowIndex) => {
    if (rowIndex !== activeIndex || row.sets.length <= 1) return row
    return { ...row, sets: row.sets.filter((_, setIndex) => setIndex !== index) }
  }))

  const save = () => {
    const valid = activeRow.sets.filter((set) => Number(set.reps) > 0)
    if (!valid.length) {
      setNotice('Registra al menos una serie con repeticiones mayores que cero.')
      return
    }
    setRows((currentRows) => currentRows.map((row, index) => (
      index === activeIndex ? { ...row, ...summarizeSets(row.sets), done: true } : row
    )))
    setNotice('Ejercicio marcado como realizado. Puedes continuar o finalizar la sesión.')
    if (activeIndex < rows.length - 1) setCurrent(activeIndex + 1)
  }

  const resetRest = () => setRows((currentRows) => currentRows.map((row, index) => (
    index === activeIndex
      ? { ...row, sets: row.sets.map((set) => ({ ...set, descanso: Number(activeExercise.descanso) || 0 })) }
      : row
  )))

  const finish = async () => {
    if (!done) {
      setNotice('Marca al menos un ejercicio como realizado antes de finalizar.')
      return
    }
    if (finishing || savingWorkout) return
    setFinishing(true)
    setNotice(dataMode === 'demo'
      ? 'Registrando la sesión de demostración en este navegador…'
      : 'Guardando el entrenamiento en PostgreSQL…')
    try {
      const minutes = Math.max(1, Math.round(elapsed / 60))
      const saved = await finishWorkout(rows, minutes, { clientRequestId: requestKey })
      if (saved) {
        setFinished(true)
        nav('/progreso')
      } else {
        setNotice('No se registró ninguna serie. Marca al menos un ejercicio como realizado.')
      }
    } catch (error) {
      // La sesión sigue abierta y el borrador se conserva para reintentar.
      setNotice(error?.message || 'No se pudo guardar el entrenamiento. Revisa tu conexión e inténtalo de nuevo.')
    } finally {
      setFinishing(false)
    }
  }

  return (
    <div className="page workout-page">
      <div className="page-head">
        <div>
          <Badge tone="cyan">ENTRENAMIENTO ACTIVO</Badge>
          <h1>{routine.sesion_hoy}</h1>
          <p>
            {dataMode === 'demo'
              ? 'Sesión de demostración: el resultado se guarda en este navegador y no se envía a PostgreSQL.'
              : 'Registra cada serie. El entrenamiento se guarda en PostgreSQL al finalizar.'}
          </p>
        </div>
        <div className="head-actions">
          <Button variant="ghost" onClick={() => setRunning(!running)}>
            {running ? <Pause size={17} /> : <Play size={17} />} {running ? 'Pausar' : 'Reanudar'}
          </Button>
          <Button onClick={finish} disabled={finishing || savingWorkout}>
            {finishing || savingWorkout ? <Loader2 className="spin" size={17} /> : <CheckCircle2 size={17} />}
            {finishing || savingWorkout ? 'Guardando…' : 'Finalizar entrenamiento'}
          </Button>
        </div>
      </div>

      {notice && <div className="notice"><TimerReset size={16} />{notice}</div>}

      <Card className="workout-progress">
        <div><b>Progreso de sesión</b><span>{done}/{rows.length} ejercicios registrados · {totalSets} series capturadas</span></div>
        <div className="progress-track"><i style={{ width: `${pct}%` }} /></div>
        <strong>{pct}%</strong>
      </Card>

      <div className="workout-layout">
        <div className="workout-list">
          {exercises.map((exercise, index) => (
            <button
              key={`${exercise.id_ejercicio ?? exercise.nombre}-${index}`}
              className={`workout-nav-card ${activeIndex === index ? 'current' : ''} ${rows[index]?.done ? 'complete' : ''}`}
              onClick={() => setCurrent(index)}
            >
              <span>{rows[index]?.done ? <CheckCircle2 /> : exercise.orden}</span>
              <div>
                <b>{exercise.nombre}</b>
                <small>{exercise.series}×{exercise.reps_objetivo} · {exercise.carga_objetivo} {exercise.unidad}</small>
              </div>
              <ChevronRight />
            </button>
          ))}
        </div>

        <Card className="workout-editor">
          <div className="workout-editor-head">
            <div>
              <span className="round-icon"><Dumbbell /></span>
              <div>
                <small>EJERCICIO {activeIndex + 1} DE {exercises.length}</small>
                <h2>{activeExercise.nombre}</h2>
                <p>{activeExercise.grupo_muscular}</p>
              </div>
            </div>
            <Button variant="ai" onClick={() => nav('/analisis')}>
              <ScanLine size={17} /> Ver técnica
            </Button>
          </div>

          <div className="plan-vs-real">
            <div className="target-panel">
              <span>PLAN OBJETIVO</span>
              <b>{activeExercise.series} series · {activeExercise.reps_objetivo} reps · {activeExercise.carga_objetivo} {activeExercise.unidad}</b>
              <small>RIR {activeExercise.rir_objetivo} · Descanso {activeExercise.descanso}s</small>
            </div>
            <div className="timer-panel">
              <Clock3 />
              <b>{formatDuration(elapsed)}</b>
              <small>{running ? 'Duración actual' : 'En pausa'}</small>
            </div>
          </div>

          <div className="section-title"><Dumbbell /><h3>Series individuales</h3><Badge tone="cyan">{activeRow.sets.length} series</Badge></div>
          <div className="set-list">
            {activeRow.sets.map((set, index) => (
              <div className="set-row" key={`${activeExercise.id_ejercicio}-${index}`}>
                <span className="set-index">#{index + 1}</span>
                <Num label="Reps" value={set.reps} min="0" max="1000" onChange={(value) => updateSet(index, 'reps', value)} />
                <Num label="Carga (kg)" value={set.carga} min="0" step="0.5" onChange={(value) => updateSet(index, 'carga', value)} />
                <Num label="RPE" value={set.rpe} min="0" max="10" step="0.5" placeholder="—" onChange={(value) => updateSet(index, 'rpe', value)} />
                <Num label="Descanso (s)" value={set.descanso} min="0" max="3600" onChange={(value) => updateSet(index, 'descanso', value)} />
                <Button variant="ghost" className="set-remove" onClick={() => removeSet(index)} disabled={activeRow.sets.length <= 1} aria-label={`Eliminar serie ${index + 1}`}>
                  <Trash2 size={15} />
                </Button>
              </div>
            ))}
          </div>

          <div className="workout-actions">
            <Button variant="ghost" onClick={addSet}><Plus size={17} /> Añadir serie</Button>
            <Button variant="ghost" onClick={resetRest}>
              <TimerReset size={17} /> Restaurar descanso
            </Button>
            <Button onClick={save}><Save size={17} /> Guardar ejercicio</Button>
          </div>
        </Card>
      </div>
    </div>
  )
}

function Num({ label, value, onChange, ...rest }) {
  return (
    <label className="control numeric">
      <span>{label}</span>
      <input type="number" value={value} onChange={(event) => {
        const raw = event.target.value
        onChange(raw === '' ? '' : Number(raw))
      }} {...rest} />
    </label>
  )
}
