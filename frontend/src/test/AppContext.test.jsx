import React from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { AppProvider, useApp } from '../context/AppContext'

function Probe() {
  const { user, setUser, history, progress, finishWorkout, dataMode } = useApp()
  return (
    <div>
      <span data-testid="mode">{dataMode}</span>
      <span data-testid="history">{history.length}</span>
      <span data-testid="compliance">{progress.cumplimiento}</span>
      <span data-testid="name">{user.nombre}</span>
      <button type="button" onClick={() => finishWorkout([
        { done: true, rpe: 8 },
        { done: true, rpe: 10 },
        { done: false, rpe: 6 }
      ], 43)}>Finalizar</button>
      <button type="button" onClick={() => setUser({ ...user, nombre: 'Ana Pérez' })}>Guardar</button>
    </div>
  )
}

describe('AppContext', () => {
  beforeEach(() => localStorage.clear())

  it('expone el modo demo de forma explícita', () => {
    render(<AppProvider><Probe /></AppProvider>)
    expect(screen.getByTestId('mode')).toHaveTextContent('demo')
  })

  it('solo registra los ejercicios realizados y calcula el cumplimiento real', async () => {
    const user = userEvent.setup()
    render(<AppProvider><Probe /></AppProvider>)

    await user.click(screen.getByRole('button', { name: 'Finalizar' }))

    expect(screen.getByTestId('history')).toHaveTextContent('5')
    expect(screen.getByTestId('compliance')).toHaveTextContent('67')
  })

  it('no registra una sesión sin ejercicios realizados', async () => {
    const user = userEvent.setup()
    function EmptyProbe() {
      const { history, finishWorkout } = useApp()
      return <div>
        <span data-testid="history">{history.length}</span>
        <button type="button" onClick={() => finishWorkout([{ done: false, rpe: 7 }], 20)}>Vacío</button>
      </div>
    }
    render(<AppProvider><EmptyProbe /></AppProvider>)

    await user.click(screen.getByRole('button', { name: 'Vacío' }))

    expect(screen.getByTestId('history')).toHaveTextContent('4')
  })

  it('persiste el perfil actualizado en localStorage', async () => {
    const user = userEvent.setup()
    render(<AppProvider><Probe /></AppProvider>)

    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(screen.getByTestId('name')).toHaveTextContent('Ana Pérez')
    expect(JSON.parse(localStorage.getItem('sf_user')).nombre).toBe('Ana Pérez')
  })
})
