import React from 'react'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../services/api', () => ({
  api: {
    me: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    updateProfile: vi.fn(),
    health: vi.fn()
  }
}))

import { api } from '../services/api'
import App from '../App'
import { AppProvider } from '../context/AppContext'
import { AuthProvider } from '../context/AuthContext'

const realUser = {
  id_usuario: 101,
  nombre: 'Ana Real',
  email: 'ana@example.com',
  edad: 30,
  estatura: 170,
  peso_actual: 64,
  nivel_condicion: 'Intermedio',
  objetivo_principal: 'Fuerza',
  frecuencia_semana: 4,
  tiempo_sesion: 60,
  equipamiento: 'Gimnasio',
  preferencias_ia: { carga: true, descanso: true, coach: true }
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <AppProvider>
          <App />
        </AppProvider>
      </AuthProvider>
    </MemoryRouter>
  )
}

describe('Protección de rutas', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
    api.health.mockResolvedValue({ ok: true, ai_configured: false, mode: 'demo' })
    api.logout.mockResolvedValue(null)
  })

  it('redirige a login al abrir /inicio sin sesión', async () => {
    api.me.mockRejectedValue(Object.assign(new Error('No autorizado'), { status: 401 }))

    renderAt('/inicio')

    expect(await screen.findByRole('button', { name: 'Iniciar sesión' })).toBeInTheDocument()
    expect(screen.queryByText(/Hola María/)).not.toBeInTheDocument()
  })

  it('bloquea también el acceso directo a /perfil', async () => {
    api.me.mockRejectedValue(Object.assign(new Error('No autorizado'), { status: 401 }))

    renderAt('/perfil')

    expect(await screen.findByRole('button', { name: 'Iniciar sesión' })).toBeInTheDocument()
    expect(screen.queryByText('Perfil de Usuario y Objetivos')).not.toBeInTheDocument()
  })

  it('permite el registro cuando no hay sesión', async () => {
    api.me.mockRejectedValue(Object.assign(new Error('No autorizado'), { status: 401 }))

    renderAt('/registro')

    expect(await screen.findByRole('heading', { name: 'Cuenta' })).toBeInTheDocument()
    expect(screen.getByText(/La contraseña se envía a FastAPI/)).toBeInTheDocument()
  })

  it('muestra /inicio con el usuario real autenticado', async () => {
    api.me.mockResolvedValue({ user: realUser })

    renderAt('/inicio')

    expect(await screen.findByText(/Hola Ana/)).toBeInTheDocument()
    expect(screen.getByText('Ana Real')).toBeInTheDocument()
  })

  it('muestra el perfil del usuario real, no a María González', async () => {
    api.me.mockResolvedValue({ user: realUser })

    renderAt('/perfil')

    expect(await screen.findByText('Perfil de Usuario y Objetivos')).toBeInTheDocument()
    expect(screen.getByText('Ana Real')).toBeInTheDocument()
    expect(screen.queryByText('María González')).not.toBeInTheDocument()
  })

  it('mantiene el modo demo separado de una sesión autenticada', async () => {
    sessionStorage.setItem('sf_demo', '1')

    renderAt('/inicio')

    expect(await screen.findByText(/Hola María/)).toBeInTheDocument()
    expect(screen.getAllByText('MODO DEMO').length).toBeGreaterThan(0)
    expect(screen.getByRole('status')).toHaveTextContent('MODO DEMO')
    expect(api.me).not.toHaveBeenCalled()
  })
})
