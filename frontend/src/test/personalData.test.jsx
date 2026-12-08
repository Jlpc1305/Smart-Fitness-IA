import React from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../services/api', () => ({
  api: {
    me: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    updateProfile: vi.fn(),
    routines: vi.fn(),
    routine: vi.fn(),
    createRoutine: vi.fn(),
    updateRoutine: vi.fn(),
    exercises: vi.fn(),
    workouts: vi.fn(),
    workout: vi.fn(),
    createWorkout: vi.fn(),
    progressSummary: vi.fn(),
    health: vi.fn(),
    coach: vi.fn(),
    generateRoutine: vi.fn(),
    analyzeProgress: vi.fn()
  }
}))

import { api } from '../services/api'
import { AuthProvider, useAuth } from '../context/AuthContext'
import { AppProvider, useApp } from '../context/AppContext'

const realUser = {
  id_usuario: 501,
  nombre: 'Lucía Real',
  email: 'lucia@example.com',
  edad: 31,
  estatura: 170,
  peso_actual: 64,
  nivel_condicion: 'Intermedio',
  objetivo_principal: 'Fuerza',
  frecuencia_semana: 4,
  tiempo_sesion: 60
}

const realRoutine = {
  id_rutina: 91,
  nombre: 'Rutina persistida',
  version: 2,
  estado: 'Activa',
  sesion_hoy: 'Torso',
  semana_actual: 2,
  semanas_total: 8,
  objetivo: 'Fuerza',
  ejercicios: [
    {
      id_ejercicio: 7,
      nombre: 'Press de banca',
      grupo_muscular: 'Pecho',
      orden: 1,
      series: 4,
      reps_objetivo: 8,
      carga_objetivo: 50,
      unidad: 'kg',
      rir_objetivo: 2,
      descanso: 90
    }
  ]
}

const realWorkout = {
  id_entrenamiento: 44,
  id_rutina: 91,
  rutina_nombre: 'Rutina persistida',
  sesion_hoy: 'Torso',
  fecha: '2026-11-11T10:00:00Z',
  duracion_real: 45,
  estado: 'Completado',
  ejercicios_count: 1,
  rpe_promedio: 8,
  volumen: 750,
  ejercicios: []
}

const realSummary = {
  has_data: true,
  sesiones_totales: 1,
  sesiones_semana: 2,
  objetivo_semanal: 4,
  cumplimiento_semanal: 50,
  consistencia_4_semanas: 12.5,
  duracion_total: 45,
  duracion_promedio: 45,
  volumen_total: 750,
  volumen_semanal: 750,
  rpe_promedio: 8,
  progreso_cargas_pct: null,
  evolucion_cargas: [{ fecha: '2026-11-11', carga_promedio: 50 }]
}

function Probe() {
  const { user, routine, history, progress, routines, dataMode, dataLoading, dataError, finishWorkout } = useApp()
  return (
    <div>
      <span data-testid="mode">{dataMode}</span>
      <span data-testid="loading">{String(dataLoading)}</span>
      <span data-testid="error">{dataError || 'sin error'}</span>
      <span data-testid="name">{user.nombre}</span>
      <span data-testid="routine">{routine.nombre}</span>
      <span data-testid="routines">{routines.length}</span>
      <span data-testid="history">{history.length}</span>
      <span data-testid="compliance">{progress.cumplimiento ?? 'sin dato'}</span>
      <span data-testid="load-progress">{progress.progreso_cargas ?? 'sin dato'}</span>
      <button type="button" onClick={() => finishWorkout([
        {
          done: true,
          id_ejercicio: 7,
          sets: [
            { reps: 10, carga: 50, rpe: 8, descanso: 90 },
            { reps: 8, carga: 52.5, rpe: 9, descanso: 120 }
          ]
        }
      ], 30, { clientRequestId: 'req-test-personal-01' })}>Finalizar real</button>
      <button type="button" onClick={() => finishWorkout([
        { done: true, rpe: 8 },
        { done: true, rpe: 10 },
        { done: false, rpe: 6 }
      ], 43)}>Finalizar demo</button>
    </div>
  )
}

function AuthStatus() {
  const { status } = useAuth()
  return <span data-testid="auth-status">{status}</span>
}

describe('persistencia personal en React', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
    sessionStorage.clear()
    api.logout.mockResolvedValue(null)
    api.routines.mockResolvedValue([realRoutine])
    api.workouts.mockResolvedValue([realWorkout])
    api.progressSummary.mockResolvedValue(realSummary)
    api.createWorkout.mockResolvedValue({ id_entrenamiento: 45, ...realWorkout })
  })

  it('carga rutina, historial y métricas reales desde la API', async () => {
    api.me.mockResolvedValue({ user: realUser })

    render(<AuthProvider><AppProvider><Probe /></AppProvider></AuthProvider>)

    expect(await screen.findByText('Rutina persistida')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('false'))
    expect(screen.getByTestId('mode')).toHaveTextContent('real')
    expect(screen.getByTestId('name')).toHaveTextContent('Lucía Real')
    expect(screen.getByTestId('history')).toHaveTextContent('1')
    expect(screen.getByTestId('compliance')).toHaveTextContent('50')
    // progreso_cargas_pct llega nulo: no se transforma en un 0 % inventado.
    expect(screen.getByTestId('load-progress')).toHaveTextContent('sin dato')
    expect(api.routines).toHaveBeenCalled()
    expect(api.workouts).toHaveBeenCalled()
    expect(api.progressSummary).toHaveBeenCalled()
  })

  it('envía las series individuales y el identificador idempotente al backend', async () => {
    api.me.mockResolvedValue({ user: realUser })
    const user = userEvent.setup()

    render(<AuthProvider><AppProvider><Probe /></AppProvider></AuthProvider>)
    await screen.findByText('Rutina persistida')
    await user.click(screen.getByRole('button', { name: 'Finalizar real' }))

    await waitFor(() => expect(api.createWorkout).toHaveBeenCalledTimes(1))
    const payload = api.createWorkout.mock.calls[0][0]
    expect(payload.id_rutina).toBe(91)
    expect(payload.client_request_id).toBe('req-test-personal-01')
    expect(payload.ejercicios[0].id_ejercicio).toBe(7)
    expect(payload.ejercicios[0].series_real).toBe(2)
    expect(payload.ejercicios[0].series[1]).toEqual({
      numero_serie: 2,
      reps: 8,
      carga: 52.5,
      rpe: 9,
      descanso: 120
    })
    // Tras confirmar, se recargan los datos persistidos.
    await waitFor(() => expect(api.routines.mock.calls.length).toBeGreaterThan(1))
  })

  it('el modo demo no llama a los endpoints personales ni a createWorkout', async () => {
    const user = userEvent.setup()

    render(<AppProvider><Probe /></AppProvider>)
    expect(screen.getByTestId('mode')).toHaveTextContent('demo')
    expect(screen.getByTestId('history')).toHaveTextContent('4')

    await user.click(screen.getByRole('button', { name: 'Finalizar demo' }))

    expect(screen.getByTestId('history')).toHaveTextContent('5')
    expect(screen.getByTestId('compliance')).toHaveTextContent('67')
    expect(api.routines).not.toHaveBeenCalled()
    expect(api.workouts).not.toHaveBeenCalled()
    expect(api.progressSummary).not.toHaveBeenCalled()
    expect(api.createWorkout).not.toHaveBeenCalled()
  })

  it('un evento de sesión expirada devuelve la aplicación a visitante', async () => {
    api.me.mockResolvedValue({ user: realUser })

    render(<AuthProvider><AuthStatus /></AuthProvider>)
    expect(await screen.findByText('authenticated')).toBeInTheDocument()

    act(() => { window.dispatchEvent(new Event('sf:unauthorized')) })

    await waitFor(() => expect(screen.getByTestId('auth-status')).toHaveTextContent('guest'))
  })
})
