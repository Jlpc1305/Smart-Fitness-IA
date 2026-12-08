import React, { useEffect, useRef, useState } from 'react'
import { BrainCircuit, CheckCircle2, Dumbbell, Loader2, MessageSquareText, Send, Sparkles, UserRound, Volume2, VolumeX } from 'lucide-react'
import { Badge, Button, Card } from '../components/UI'
import { useApp } from '../context/AppContext'
import { api } from '../services/api'

const buildInitial = (name) => [{
  role: 'assistant',
  content: `Hola ${name}. Soy tu coach virtual. Puedo ayudarte con tu rutina y progreso. También puedes escuchar mis respuestas con el botón de audio.`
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
  const [speakingIndex, setSpeakingIndex] = useState(null)
  const end = useRef(null)

  useEffect(() => () => window.speechSynthesis?.cancel(), [])

  const speak = (content, index) => {
    if (!('speechSynthesis' in window)) return
    if (speakingIndex === index) {
      window.speechSynthesis.cancel()
      setSpeakingIndex(null)
      return
    }
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(content)
    utterance.lang = 'es-ES'
    utterance.onend = () => setSpeakingIndex(null)
    utterance.onerror = () => setSpeakingIndex(null)
    setSpeakingIndex(index)
    window.speechSynthesis.speak(utterance)
  }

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
        content: [response.answer || response.message || 'Respuesta recibida.', response.detail].filter(Boolean).join('\n\n'),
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
              <CoachAvatar talking={speakingIndex !== null} />
              <div><b>IA Coach</b><small>Chat de entrenamiento · respuestas que puedes escuchar</small></div>
            </div>
            <Badge tone="cyan">AVATAR 2.5D</Badge>
          </div>
          <div className="messages">
            {messages.map((message, index) => (
              <div key={index} className={`message ${message.role}`}>
                <span className="message-avatar">{message.role === 'assistant' ? <CoachAvatar compact /> : <UserRound />}</span>
                <div>
                  <small>
                    {message.role === 'assistant'
                      ? `IA Coach${message.source ? ` · ${sourceLabel(message.source)}` : ''}`
                      : 'Tú'}
                  </small>
                  <p>{message.content}</p>
                  {message.role === 'assistant' && index > 0 && 'speechSynthesis' in window && (
                    <button className="speak-message" type="button" onClick={() => speak(message.content, index)} aria-label={speakingIndex === index ? 'Detener lectura' : 'Leer respuesta en voz alta'}>
                      {speakingIndex === index ? <VolumeX size={14} /> : <Volume2 size={14} />}
                      {speakingIndex === index ? 'Detener' : 'Escuchar'}
                    </button>
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div className="message assistant">
                <span className="message-avatar"><CoachAvatar compact /></span>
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

function CoachAvatar({ compact = false, talking = false }) {
  return (
    <span className={`coach-avatar${compact ? ' compact' : ''}${talking ? ' talking' : ''}`} aria-hidden="true">
      <svg viewBox="0 0 96 96" role="img">
        <defs>
          <linearGradient id="coach-bg" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#102c4a"/><stop offset="1" stopColor="#254f62"/></linearGradient>
          <linearGradient id="coach-shirt" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#74efc2"/><stop offset="1" stopColor="#1c9a88"/></linearGradient>
          <linearGradient id="coach-skin" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#f5c6a5"/><stop offset="1" stopColor="#d98d72"/></linearGradient>
        </defs>
        <circle cx="48" cy="48" r="46" fill="url(#coach-bg)"/>
        <ellipse cx="48" cy="82" rx="31" ry="19" fill="#09182b" opacity=".65"/>
        <g className="coach-avatar-torso">
          <path d="M20 85c3-20 14-28 28-28s25 8 28 28" fill="url(#coach-shirt)"/>
          <path d="M37 59l11 13 11-13-5-7H42z" fill="#f4f8fb" opacity=".92"/>
        </g>
        <g className="coach-avatar-arm coach-avatar-arm-left"><path d="M26 70l10-8 9 9-8 12H24z" fill="#effcf7" opacity=".92"/></g>
        <g className="coach-avatar-arm coach-avatar-arm-right"><path d="M70 70l-10-8-9 9 8 12h13z" fill="#effcf7" opacity=".92"/></g>
        <g className="coach-avatar-head">
          <path d="M34 40c-5-17 5-27 19-27 15 0 23 10 19 27l-4 14H37z" fill="#14243b"/>
          <path d="M38 34c0-10 5-15 12-15 9 0 14 6 14 16v12c0 10-6 17-14 17s-12-7-12-17z" fill="url(#coach-skin)"/>
          <path d="M36 38c0-18 8-25 19-25 11 0 18 8 17 21-6-2-10-7-12-12-5 6-13 9-24 9z" fill="#14243b"/>
          <g className="coach-avatar-eyes"><path d="M42 42h4m8 0h4" stroke="#263449" strokeWidth="2.4" strokeLinecap="round"/></g>
          <path className="coach-avatar-mouth" d="M46 52c2 2 5 2 7 0" fill="none" stroke="#9d4d4d" strokeWidth="1.8" strokeLinecap="round"/>
          <path className="coach-avatar-mouth-open" d="M46 51c2 1 5 1 7 0v2c-2 2-5 2-7 0z" fill="#873e49"/>
          <path d="M38 47c-4-2-5 3-1 6m27-6c4-2 5 3 1 6" fill="none" stroke="#d78d72" strokeWidth="3"/>
        </g>
        <circle cx="76" cy="22" r="4" fill="#74efc2" opacity=".9"/>
        <circle cx="19" cy="43" r="2.5" fill="#b6ffe2" opacity=".65"/>
      </svg>
    </span>
  )
}
