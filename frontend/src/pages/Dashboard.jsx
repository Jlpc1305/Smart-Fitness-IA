import React from 'react'
import { Activity, ArrowRight, Bot, CalendarDays, CheckCircle2, Dumbbell, Play, ShieldCheck, Sparkles, Zap } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Badge, Button, Card, Metric } from '../components/UI'
import { useApp } from '../context/AppContext'

const pctText = (value) => (value === null || value === undefined ? '—' : `${Math.round(Number(value))}%`)
const signedText = (value) => {
  if (value === null || value === undefined) return '—'
  const numeric = Number(value)
  return `${numeric >= 0 ? '+' : ''}${numeric.toFixed(1)}%`
}

const sparklinePoints = (values = []) => {
  if (values.length < 2) return ''
  const min = Math.min(...values)
  const max = Math.max(...values)
  const span = max - min || 1
  return values.map((value, index) => {
    const x = (index / (values.length - 1)) * 300
    const y = 60 - ((value - min) / span) * 47
    return `${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
}

export default function Dashboard() {
  const { user, routine, progress, recommendation, applyRecommendation, dataMode } = useApp()
  const nav = useNavigate()
  const exercises = routine.ejercicios || []
  const totalSeries = exercises.reduce((sum, ex) => sum + (Number(ex.series) || 0), 0)
  const hasRoutine = exercises.length > 0
  const hasData = dataMode === 'demo' ? true : Boolean(progress.hasData)
  const sparkline = sparklinePoints(progress.tendencia || [])

  return <div className="page dashboard-page">
    <Card className="hero-card">
      <div className="hero-copy">
        <Badge>{hasRoutine ? 'PLAN ACTIVO' : 'SIN RUTINA ACTIVA'}</Badge>
        <h1>Hola {user.nombre?.split(' ')[0] || 'atleta'}, ¿lista para entrenar hoy?</h1>
        <p>{hasRoutine ? <>Rutina activa: <b>{routine.nombre}</b> · Semana {routine.semana_actual} de {routine.semanas_total}</> : 'Todavía no tienes una rutina activa guardada. Genera una propuesta con IA o importa tu rutina local.'}</p>
      </div>
      <div className="hero-actions">
        <Button onClick={() => nav('/entrenamiento')} disabled={!hasRoutine}><Play size={17} /> Iniciar entrenamiento de hoy</Button>
        <Button variant="ghost" onClick={() => nav('/plan')}><CalendarDays size={17} /> {hasRoutine ? 'Ver plan completo' : 'Crear mi plan'}</Button>
      </div>
    </Card>

    <div className="metric-grid four">
      <Metric label="OBJETIVO ACTUAL" value={routine.objetivo || user.objetivo_principal || '—'} hint={`Frecuencia: ${user.frecuencia_semana || '—'} días/semana · ${user.tiempo_sesion || '—'} min`} />
      <Metric label="SESIONES ESTA SEMANA" value={progress.sesiones_objetivo ? `${progress.sesiones_completadas} de ${progress.sesiones_objetivo}` : `${progress.sesiones_completadas ?? 0}`} hint={progress.cumplimiento === null || progress.cumplimiento === undefined ? 'Define tu frecuencia semanal para calcular el cumplimiento' : `Cumplimiento semanal ${pctText(progress.cumplimiento)}`} tone="cyan" />
      <Metric label="PROGRESO DE CARGAS" value={signedText(progress.progreso_cargas)} hint={progress.progreso_cargas === null || progress.progreso_cargas === undefined ? 'Requiere al menos 6 sesiones con carga' : 'Últimas 3 sesiones frente a las 3 anteriores'} />
      <Metric label="CONSISTENCIA 4 SEMANAS" value={pctText(progress.consistencia)} hint={progress.consistencia === null || progress.consistencia === undefined ? 'Aún no hay historial suficiente' : 'Sesiones completadas / sesiones programadas'} tone="cyan" />
    </div>

    <Card className="recommend-card">
      <div className="recommend-stripe" />
      <div className="recommend-main">
        <div className="recommend-head"><Badge tone="cyan"><Sparkles size={14} /> RECOMENDACIÓN DEMO · NO PERSISTIDA</Badge><span>Confianza simulada: <b>{recommendation.confianza}%</b></span><span>Fecha: {recommendation.fecha}</span></div>
        <p>{recommendation.sugerencia}</p>
        <small>Contenido de demostración. No se calcula desde PostgreSQL ni modifica tu rutina; solo puede marcarse como aplicada en esta pantalla.</small>
      </div>
      <div className="recommend-actions">
        <Button variant="cyan" onClick={applyRecommendation} disabled={recommendation.aplicada}>{recommendation.aplicada ? <CheckCircle2 size={17} /> : <ShieldCheck size={17} />} {recommendation.aplicada ? 'Aplicada' : 'Marcar como aplicada'}</Button>
        <Button variant="ghost" onClick={() => nav('/coach')}><Bot size={17} /> Consultar en IA Coach</Button>
      </div>
    </Card>

    <div className="dash-lower">
      <div className="session-column">
        <Card className="session-title">
          <div><span className="round-icon small"><Zap /></span><div><h2>{hasRoutine ? `Sesión de Hoy: ${routine.sesion_hoy}` : 'Sin sesión programada'}</h2><p>{hasRoutine ? `${totalSeries} series totales · ${exercises.length} ejercicios · Tiempo disponible: ${user.tiempo_sesion} min` : 'Crea una rutina para ver aquí tus ejercicios.'}</p></div></div>
          <Button variant="ghost" onClick={() => nav(hasRoutine ? '/entrenamiento' : '/plan')}>{hasRoutine ? 'Iniciar' : 'Crear'} <ArrowRight size={15} /></Button>
        </Card>
        {hasRoutine
          ? <div className="exercise-list">{exercises.map((ex, index) => <ExerciseRow key={`${ex.id_ejercicio ?? ex.nombre}-${index}`} ex={ex} />)}</div>
          : <Card className="empty-state compact"><Dumbbell size={22} /><span>No hay ejercicios en la rutina activa.</span></Card>}
      </div>
      <div className="side-stack">
        <CalendarCard week={routine.semana_actual} session={routine.sesion_hoy} />
        <AthleteCard user={user} progress={progress} sparkline={sparkline} hasData={hasData} />
      </div>
    </div>
  </div>
}

function ExerciseRow({ ex }) {
  return <Card className="exercise-row"><div className="exercise-visual"><span>{ex.icon || '🏋️'}</span><i>#{ex.orden}</i></div><div className="exercise-copy"><b>{ex.nombre}</b><small>{ex.grupo_muscular}</small></div><div className="exercise-metrics"><Mini label="SERIES" value={ex.series} /><Mini label="REPS" value={ex.reps_objetivo} /><Mini label="CARGA" value={`${ex.carga_objetivo}`} suffix={ex.unidad} /><Mini label="RIR" value={ex.rir_objetivo} tone="cyan" /></div></Card>
}

function Mini({ label, value, suffix, tone }) { return <div className={`mini ${tone || ''}`}><b>{value}</b>{suffix && <small>{suffix}</small>}<span>{label}</span></div> }

function CalendarCard({ week, session }) {
  const todayIndex = (new Date().getDay() + 6) % 7
  return <Card className="calendar-card"><div className="section-title"><CalendarDays /><h3>Calendario Semanal</h3><span>Semana {week || '—'}</span></div><div className="week-grid">{['L', 'M', 'X', 'J', 'V', 'S', 'D'].map((day, index) => <div className={index === todayIndex ? 'today' : ''} key={day}><b>{day}</b><span>{index === todayIndex ? 'HOY' : '○'}</span></div>)}</div><div className="next-session"><Play size={14} /><span>PRÓXIMA SESIÓN<br /><b>{session || 'Según tu plan'}</b></span><strong>Hoy</strong></div></Card>
}

function AthleteCard({ user, progress, sparkline, hasData }) {
  return <Card className="athlete-card"><div className="section-title"><Activity /><h3>Perfil de Atleta</h3><Badge>{user.nivel_condicion || '—'}</Badge></div><div className="athlete-stats"><Mini label="EDAD" value={user.edad || '—'} suffix="años" /><Mini label="ALTURA" value={user.estatura || '—'} suffix="cm" /><Mini label="PESO" value={user.peso_actual || '—'} suffix="kg" /></div>{sparkline ? <div className="sparkline"><svg viewBox="0 0 300 70" preserveAspectRatio="none"><polyline points={sparkline} fill="none" stroke="#4edea3" strokeWidth="3" /><circle cx="300" cy={sparkline.split(' ').pop().split(',')[1]} r="5" fill="#4edea3" /></svg></div> : <div className="empty-chart compact"><Activity size={20} /><span>Sin tendencia de cargas suficiente.</span></div>}<small>{hasData && progress.progreso_cargas !== null && progress.progreso_cargas !== undefined ? `Tendencia de carga · ${signedText(progress.progreso_cargas)} en las últimas sesiones` : 'Se necesitan al menos 6 sesiones con carga para calcular la tendencia.'}</small></Card>
}
