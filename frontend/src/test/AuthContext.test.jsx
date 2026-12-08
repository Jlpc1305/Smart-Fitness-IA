import React from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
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
import { AuthProvider, useAuth } from '../context/AuthContext'

const realUser = {
  id_usuario: 101,
  nombre: 'Ana Real',
  email: 'ana@example.com',
  edad: 30,
  objetivo_principal: 'Fuerza'
}

function Probe() {
  const auth = useAuth()
  const [error, setError] = React.useState('')
  const run = (promise) => promise.catch((err) => setError(err.message))
  return (
    <div>
      <span data-testid="status">{auth.status}</span>
      <span data-testid="name">{auth.user?.nombre ?? 'sin usuario'}</span>
      <span data-testid="error">{error}</span>
      <button type="button" onClick={() => run(auth.login({ email: 'ana@example.com', password: 'ClaveSegura123!' }))}>Login</button>
      <button type="button" onClick={() => run(auth.login({ email: 'ana@example.com', password: 'mal' }))}>Login malo</button>
      <button type="button" onClick={() => auth.logout()}>Logout</button>
      <button type="button" onClick={() => auth.enterDemo()}>Demo</button>
      <button type="button" onClick={() => run(auth.updateProfile({ nombre: 'Ana Actualizada' }))}>Actualizar</button>
    </div>
  )
}

describe('AuthContext', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
    api.health.mockResolvedValue({ ok: true })
    api.logout.mockResolvedValue(null)
  })

  it('recupera una sesión válida al cargar', async () => {
    api.me.mockResolvedValue({ user: realUser })

    render(<AuthProvider><Probe /></AuthProvider>)

    expect(await screen.findByText('authenticated')).toBeInTheDocument()
    expect(screen.getByTestId('name')).toHaveTextContent('Ana Real')
  })

  it('trata un 401 como visitante sin sesión', async () => {
    api.me.mockRejectedValue(Object.assign(new Error('No autorizado'), { status: 401 }))

    render(<AuthProvider><Probe /></AuthProvider>)

    expect(await screen.findByText('guest')).toBeInTheDocument()
    expect(screen.getByTestId('name')).toHaveTextContent('sin usuario')
  })

  it('inicia sesión y actualiza el usuario autenticado', async () => {
    api.me.mockRejectedValue(Object.assign(new Error('No autorizado'), { status: 401 }))
    api.login.mockResolvedValue({ user: realUser })
    const user = userEvent.setup()

    render(<AuthProvider><Probe /></AuthProvider>)
    await screen.findByText('guest')
    await user.click(screen.getByRole('button', { name: 'Login' }))

    expect(await screen.findByText('authenticated')).toBeInTheDocument()
    expect(screen.getByTestId('name')).toHaveTextContent('Ana Real')
  })

  it('muestra el error de credenciales incorrectas', async () => {
    api.me.mockRejectedValue(Object.assign(new Error('No autorizado'), { status: 401 }))
    api.login.mockRejectedValue(new Error('Correo o contraseña incorrectos.'))
    const user = userEvent.setup()

    render(<AuthProvider><Probe /></AuthProvider>)
    await screen.findByText('guest')
    await user.click(screen.getByRole('button', { name: 'Login malo' }))

    expect(await screen.findByTestId('error')).toHaveTextContent('Correo o contraseña incorrectos.')
  })

  it('cierra sesión y vuelve a visitante', async () => {
    api.me.mockResolvedValue({ user: realUser })
    const user = userEvent.setup()

    render(<AuthProvider><Probe /></AuthProvider>)
    await screen.findByText('authenticated')
    await user.click(screen.getByRole('button', { name: 'Logout' }))

    expect(await screen.findByText('guest')).toBeInTheDocument()
    expect(api.logout).toHaveBeenCalled()
  })

  it('el modo demo es explícito y no llama a login', async () => {
    api.me.mockRejectedValue(Object.assign(new Error('No autorizado'), { status: 401 }))
    const user = userEvent.setup()

    render(<AuthProvider><Probe /></AuthProvider>)
    await screen.findByText('guest')
    await user.click(screen.getByRole('button', { name: 'Demo' }))

    expect(await screen.findByText('demo')).toBeInTheDocument()
    expect(screen.getByTestId('name')).toHaveTextContent('María González')
    expect(api.login).not.toHaveBeenCalled()
  })

  it('actualiza el perfil real mediante la API', async () => {
    api.me.mockResolvedValue({ user: realUser })
    api.updateProfile.mockResolvedValue({ user: { ...realUser, nombre: 'Ana Actualizada' } })
    const user = userEvent.setup()

    render(<AuthProvider><Probe /></AuthProvider>)
    await screen.findByText('authenticated')
    await user.click(screen.getByRole('button', { name: 'Actualizar' }))

    expect(await screen.findByText('Ana Actualizada')).toBeInTheDocument()
    expect(api.updateProfile).toHaveBeenCalledWith({ nombre: 'Ana Actualizada' })
  })
})
