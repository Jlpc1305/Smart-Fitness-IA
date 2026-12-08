import React, { useEffect, useState } from 'react'
import { Bell, LogOut, Search, Wifi, WifiOff } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useApp } from '../context/AppContext'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'

function initials(name = '') {
  return name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase() || 'SF'
}

export default function Topbar() {
  const { user, routine, dataMode } = useApp()
  const { logout } = useAuth()
  const nav = useNavigate()
  const [health, setHealth] = useState(null)
  const [closing, setClosing] = useState(false)

  const closeSession = async () => {
    setClosing(true)
    try {
      await logout()
      nav('/login', { replace: true })
    } finally {
      setClosing(false)
    }
  }

  useEffect(() => {
    let active = true
    api.health()
      .then((data) => { if (active) setHealth(data) })
      .catch(() => { if (active) setHealth({ ok: false, ai_configured: false, mode: 'offline' }) })
    return () => { active = false }
  }, [])

  const backendUp = health?.ok === true
  const aiReady = backendUp && health?.ai_configured === true
  const statusLabel = health === null
    ? 'COMPROBANDO...'
    : aiReady
      ? 'IA CONFIGURADA'
      : backendUp
        ? 'MODO DEMO'
        : 'SIN BACKEND'
  const statusTitle = health === null
    ? 'Comprobando el estado del backend'
    : aiReady
      ? `Gemini configurado con el modelo ${health.model}`
      : backendUp
        ? 'El backend responde, pero Gemini no está configurado. Se usará el modo de respaldo.'
        : 'No se pudo contactar con FastAPI. Se usarán solo los datos locales.'

  return (
    <header className="topbar">
      <div className="searchbox">
        <Search size={16} />
        <input
          placeholder="Buscador (próximamente)"
          disabled
          title="La búsqueda todavía no está implementada"
        />
      </div>
      <div className="top-actions">
        <div className={`ai-status ${aiReady ? 'ok' : 'demo'}`} title={statusTitle}>
          {aiReady ? <Wifi size={14} /> : <WifiOff size={14} />} {statusLabel}
        </div>
        <button
          type="button"
          className="icon-btn"
          title="Notificaciones pendientes"
          aria-label="Notificaciones (pendiente)"
          disabled
        >
          <Bell size={18} />
        </button>
        <button
          type="button"
          className="icon-btn"
          title={dataMode === 'demo' ? 'Salir del modo demo' : 'Cerrar sesión'}
          aria-label={dataMode === 'demo' ? 'Salir del modo demo' : 'Cerrar sesión'}
          onClick={closeSession}
          disabled={closing}
        >
          <LogOut size={18} />
        </button>
        <div className="user-chip">
          <div>
            <b>{user.nombre}</b>
            <small>{dataMode === 'demo' ? 'DEMO' : 'SESIÓN REAL'} · {routine.objetivo || 'Sin objetivo'} · Semana {routine.semana_actual || '—'}</small>
          </div>
          <div className="avatar">{initials(user.nombre)}</div>
        </div>
      </div>
    </header>
  )
}
