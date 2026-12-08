import React, { useRef, useState } from 'react'
import { Bot, BrainCircuit, CheckCircle2, Dumbbell, Loader2, MessageSquareText, Send, Sparkles, UserRound } from 'lucide-react'
import { Badge, Button, Card } from '../components/UI'
import { useApp } from '../context/AppContext'
import { api } from '../services/api'

const buildInitial = (name) => [{
  role: 'assistant',
  content: `Hola ${name}. Tengo disponible tu perfil, rutina activa y progreso reciente. Esta conversación usa Gemini cuando está configurado; si no, verás una respuesta de respaldo. El historial de chat todavía no se guarda.`
}]

const sourceLabel = (source) => {
  if (source === 'gemini') return 'Gemini'
  if (source === 'fallback') return 'respaldo'
  if (source === 'offline') return 'sin conexión'
  return ''
}

export default function Coach() {
  const { user, routine, progress, recommendation, applyRecommendation } = useApp()
  const [messages, setMessages] = useState(() => buildInitial(user.nombre?.split(' ')[0] || 'atleta'))
  const [text, setText] = useState('')
  const [loading, setLoading] = useState(false)
  const end = useRef(null)

  const sendMessage = async (raw) => {
    const question = String(raw || '').trim()
    if (!question || loading) return

    setText('')
    setMessages((current) => [...current, { role: 'user', content: question }])
    setLoading(true)
    try {
      const response = await api.coach({
        message: question,
        profile: user,
        routine,
        progress,
        recommendation
      })
      const source = response.source === 'gemini' ? 'gemini' : 'fallback'
      setMessages((current) => [...current, {
        role: 'assistant',
        content: response.answer || response.message || 'Respuesta recibida.',
        source
      }])
    } catch {
      setMessages((current) => [...current, {
        role: 'assistant',
        content: 'El servicio de IA no está disponible ahora. Tus datos y rutina se mantienen sin cambios.',
        source: 'offline'
      }])
    } finally {
      setLoading(false)
      setTimeout(() => end.current?.scrollIntoView({ behavior: 'smooth' }), 50)
    }
  }

  const send = (event) => {
    event?.preventDefault()
    sendMessage(text)
  }

  return (
    <div className="page coach-page">
      <div className="page-head">
        <div>
          <Badge tone="cyan"><BrainCircuit size={14} /> IA COACH INTELIGENTE</Badge>
          <h1>Coach conversacional</h1>
          <p>Respuestas contextualizadas con tu perfil, rutina y progreso.</p>
        </div>
        <div className="coach-day"><span>Hoy</span><b>{routine.sesion_hoy}</b></div>
      </div>

      <div className="coach-layout">
        <Card className="chat-card">
          <div className="chat-head">
            <div>
              <span className="round-icon"><Bot /></span>
              <div><b>IA Coach</b><small>Contexto: perfil + rutina + progreso</small></div>
            </div>
            <Badge>CONTEXTO DEMO</Badge>
          </div>
          <div className="messages">
            {messages.map((message, index) => (
              <div key={index} className={`message ${message.role}`}>
                <span className="message-avatar">{message.role === 'assistant' ? <Bot /> : <UserRound />}</span>
                <div>
                  <small>
                    {message.role === 'assistant'
                      ? `IA Coach${message.source ? ` · ${sourceLabel(message.source)}` : ''}`
                      : 'Tú'}
                  </small>
                  <p>{message.content}</p>
                </div>
              </div>
            ))}
            {loading && (
              <div className="message assistant">
                <span className="message-avatar"><Bot /></span>
                <div><small>IA Coach</small><p className="thinking"><Loader2 className="spin" /> Analizando tu contexto...</p></div>
              </div>
            )}
            <div ref={end} />
          </div>
          <form className="chat-input" onSubmit={send}>
            <MessageSquareText />
            <input
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Escribe una consulta sobre tu entrenamiento..."
              aria-label="Consulta para el coach"
            />
            <button type="submit" aria-label="Enviar consulta" disabled={loading || !text.trim()}>
              <Send />
            </button>
          </form>
          <div className="coach-disclaimer">Las recomendaciones son orientativas y no sustituyen una evaluación profesional de salud.</div>
        </Card>

        <div className="coach-side">
          <Card>
            <h3>Resumen del día</h3>
            {routine.ejercicios?.length
              ? routine.ejercicios.slice(0, 2).map((exercise) => (
                <div className="coach-stat" key={exercise.id_ejercicio ?? exercise.nombre}>
                  <span>{exercise.nombre}</span><b>{exercise.carga_objetivo} {exercise.unidad}</b>
                </div>
              ))
              : <div className="coach-stat"><span>Rutina</span><b>Sin rutina activa</b></div>}
            <div className="coach-stat"><span>Peso</span><b>{user.peso_actual ?? '—'} kg</b></div>
            <div className="coach-stat"><span>Consistencia</span><b>{progress.consistencia === null || progress.consistencia === undefined ? '—' : `${Math.round(progress.consistencia)}%`}</b></div>
          </Card>

          <Card className="mini-rec">
            <Badge tone="cyan"><Sparkles size={13} /> RECOMENDACIÓN DEMO</Badge>
            <p>{recommendation.sugerencia || 'Sin recomendación disponible.'}</p>
            <Button variant="cyan" onClick={applyRecommendation} disabled={recommendation.aplicada}>
              <CheckCircle2 size={16} /> {recommendation.aplicada ? 'Aplicada' : 'Marcar como aplicada'}
            </Button>
          </Card>

          <Card>
            <h3>Accesos rápidos</h3>
            <button type="button" className="quick" onClick={() => sendMessage('¿Qué debo entrenar hoy?')} disabled={loading}>
              <Dumbbell />¿Qué debo entrenar hoy?
            </button>
            <button type="button" className="quick" onClick={() => sendMessage('Explícame mi progreso')} disabled={loading}>
              <Sparkles />Explícame mi progreso
            </button>
          </Card>
        </div>
      </div>
    </div>
  )
}
