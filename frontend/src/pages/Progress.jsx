import React, { useState } from 'react'
import { BarChart3, BrainCircuit, CalendarDays, Clock3, Loader2, ShieldAlert, Sparkles, TrendingUp } from 'lucide-react'
import { Badge, Button, Card, Metric } from '../components/UI'
import { useApp } from '../context/AppContext'
import { api } from '../services/api'

const formatPct = (value) => (value === null || value === undefined ? '—' : `${Math.round(Number(value))}%`)
const formatNumber = (value, digits = 0) => {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—'
  return Number(value).toLocaleString('es-ES', { maximumFractionDigits: digits })
}
const signedPct = (value) => {
  if (value === null || value === undefined) return '—'
  const numeric = Number(value)
  return `${numeric >= 0 ? '+' : ''}${numeric.toFixed(1)}%`
}

export default function Progress() {
  const { progress, history, user, routine, dataMode, dataLoading, dataError } = useApp()
  const [analysis, setAnalysis] = useState(null)
  const [loading, setLoading] = useState(false)

  const run = async () => {
    setLoading(true)
    try {
      const response = await api.analyzeProgress({ profile: user, routine, history, progress })
      setAnalysis({ text: response.summary || response.recommendation || JSON.stringify(response), source: response.source })
    } catch {
      setAnalysis({ text: 'La IA no está disponible ahora. El historial se conserva y puedes volver a intentar luego.', source: 'offline' })
    } finally {
      setLoading(false)
    }
  }

  const hasData = dataMode === 'demo' ? history.length > 0 : Boolean(progress.hasData)
  const trend = Array.isArray(progress.tendencia) ? progress.tendencia : []
  const min = trend.length ? Math.min(...trend) : 0
  const max = trend.length ? Math.max(...trend) : 0
  const span = max - min || 1
  const pts = trend.map((value, index) => {
    const x = trend.length === 1 ? 135 : (index / (trend.length - 1)) * 270
    const y = 100 - ((value - min) / span) * 80
    return `${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
  const rpePct = progress.rpe_promedio === null || progress.rpe_promedio === undefined
    ? null
    : Math.min(100, Math.round(Number(progress.rpe_promedio) * 10))
  const sessionPct = progress.sesiones_objetivo
    ? Math.min(100, Math.round((Number(progress.sesiones_completadas) / Number(progress.sesiones_objetivo)) * 100))
    : null
  const bars = [
    ['Cumplimiento semanal', progress.cumplimiento, formatPct(progress.cumplimiento)],
    ['Consistencia 4 semanas', progress.consistencia, formatPct(progress.consistencia)],
    ['RPE promedio', rpePct, progress.rpe_promedio === null || progress.rpe_promedio === undefined ? '—' : Number(progress.rpe_promedio).toFixed(1)],
    ['Sesiones de la semana', sessionPct, progress.sesiones_objetivo ? `${progress.sesiones_completadas}/${progress.sesiones_objetivo}` : '—']
  ]
  const analysisSource = analysis?.source === 'gemini' ? 'GEMINI' : analysis?.source === 'offline' ? 'SIN CONEXIÓN' : 'RESPALDO'

  return <div className="page">
    <div className="page-head">
      <div><Badge>ANÁLISIS DE RENDIMIENTO</Badge><h1>Seguimiento de Progreso</h1><p>Métricas calculadas a partir de tus entrenamientos guardados{dataMode === 'real' ? ' en PostgreSQL' : ' en este navegador (demo)'}.</p></div>
      <Button variant="ai" onClick={run} disabled={loading}>{loading ? <Loader2 className="spin" size={17} /> : <BrainCircuit size={17} />} Analizar progreso con IA</Button>
    </div>

    {dataLoading && <div className="notice"><Loader2 className="spin" size={16} />Calculando métricas desde PostgreSQL…</div>}
    {dataError && <div className="notice"><ShieldAlert size={16} /><Badge>POSTGRESQL</Badge><span>{dataError}</span></div>}
    {analysis && <div className="notice"><Sparkles size={16} /><Badge tone={analysis.source === 'gemini' ? 'cyan' : 'primary'}>{analysisSource}</Badge><span><b>Análisis:</b> {analysis.text}</span></div>}

    {!hasData && !dataLoading && <Card className="empty-state">
      <BarChart3 size={28} />
      <b>Aún no hay entrenamientos para calcular métricas</b>
      <p>Las sesiones, el volumen, el RPE y la evolución de cargas aparecerán aquí cuando registres tu primer entrenamiento. No se muestran porcentajes inventados.</p>
    </Card>}

    <div className="metric-grid four">
      <Metric label="PESO ACTUAL" value={user.peso_actual ?? '—'} suffix={user.peso_actual ? ' kg' : ''} hint="última medición del perfil" />
      <Metric label="VOLUMEN SEMANAL" value={hasData ? formatNumber(progress.volumen_semanal) : '—'} suffix={hasData ? ' kg' : ''} hint="Σ reps × carga de la semana" tone="cyan" />
      <Metric label="CUMPLIMIENTO SEMANAL" value={formatPct(progress.cumplimiento)} suffix={progress.cumplimiento === null || progress.cumplimiento === undefined ? '' : '%'} hint={progress.sesiones_objetivo ? `${progress.sesiones_completadas} de ${progress.sesiones_objetivo} sesiones` : 'define tu frecuencia semanal'} />
      <Metric label="PROGRESO DE CARGAS" value={signedPct(progress.progreso_cargas)} hint={progress.progreso_cargas === null || progress.progreso_cargas === undefined ? 'requiere al menos 6 sesiones' : 'últimas 3 vs. 3 anteriores'} tone="cyan" />
    </div>

    <div className="progress-grid">
      <Card className="chart-card">
        <div className="section-title"><TrendingUp /><h3>Evolución de cargas</h3><Badge>{dataMode === 'demo' ? 'DEMO' : 'POSTGRESQL'}</Badge></div>
        {trend.length >= 2
          ? <><svg viewBox="0 0 280 110" className="big-chart"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#4edea3" stopOpacity=".28" /><stop offset="1" stopColor="#4edea3" stopOpacity="0" /></linearGradient></defs><polyline points={pts} fill="none" stroke="#4edea3" strokeWidth="4" /><polygon points={`0,110 ${pts} 270,110`} fill="url(#g)" /></svg><div className="chart-labels"><span>Más antigua</span><span>Más reciente</span></div></>
          : <div className="empty-chart"><TrendingUp size={22} /><span>{trend.length ? 'Se necesitan al menos dos sesiones con carga registrada para dibujar una tendencia.' : 'Sin cargas registradas todavía.'}</span></div>}
      </Card>
      <Card>
        <div className="section-title"><BarChart3 /><h3>Resumen semanal</h3></div>
        <div className="bar-list">{bars.map(([name, value, display]) => <div key={name}><span>{name}<b>{display}</b></span><div><i style={{ width: `${value === null || value === undefined ? 0 : Math.max(0, Math.min(100, value))}%` }} /></div></div>)}</div>
      </Card>
    </div>

    <Card className="history-card">
      <div className="section-title"><CalendarDays /><h3>Historial de entrenamientos recientes</h3><Badge tone="cyan">{history.length} sesiones</Badge></div>
      {history.length
        ? <div className="table-wrap"><table><thead><tr><th>Fecha</th><th>Sesión</th><th>Ejercicios</th><th>Duración</th><th>RPE promedio</th><th>Estado</th><th>Origen</th></tr></thead><tbody>{history.map((item, index) => <tr key={item.id_entrenamiento ?? `${item.fecha}-${index}`}><td>{item.fecha}</td><td>{item.sesion}</td><td>{item.ejercicios}</td><td>{item.duracion} min</td><td>{item.rpe ?? '—'}</td><td><Badge>{item.estado}</Badge></td><td><Badge tone={item.demo ? 'primary' : 'cyan'}>{item.demo ? 'DEMO' : 'POSTGRESQL'}</Badge></td></tr>)}</tbody></table></div>
        : <div className="empty-state compact"><Clock3 size={22} /><span>No hay entrenamientos registrados todavía.</span></div>}
    </Card>
  </div>
}
