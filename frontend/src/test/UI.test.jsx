import React from 'react'
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Button, DemoNotice } from '../components/UI'

describe('UI', () => {
  it('los botones usan type=button por defecto para no enviar formularios sin querer', () => {
    render(<Button>Guardar</Button>)
    expect(screen.getByRole('button', { name: 'Guardar' })).toHaveAttribute('type', 'button')
  })

  it('permite sobrescribir el type cuando se necesita un submit', () => {
    render(<Button type="submit">Enviar</Button>)
    expect(screen.getByRole('button', { name: 'Enviar' })).toHaveAttribute('type', 'submit')
  })

  it('el aviso de demo identifica claramente los datos simulados', () => {
    render(<DemoNotice>Datos guardados en el navegador.</DemoNotice>)
    expect(screen.getByRole('status')).toHaveTextContent('MODO DEMO')
    expect(screen.getByRole('status')).toHaveTextContent('Datos guardados en el navegador.')
  })
})
