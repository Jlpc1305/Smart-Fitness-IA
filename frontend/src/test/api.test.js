import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../services/api'

const response = (body, { ok = true, status = 200 } = {}) => ({
  ok,
  status,
  json: async () => body,
  text: async () => JSON.stringify(body)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('api client', () => {
  it('devuelve el JSON del backend en una respuesta correcta', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ ok: true, mode: 'demo' }))
    vi.stubGlobal('fetch', fetchMock)

    const result = await api.health()

    expect(result).toEqual({ ok: true, mode: 'demo' })
    expect(fetchMock).toHaveBeenCalledWith('/api/health', expect.objectContaining({
      headers: expect.objectContaining({ Accept: 'application/json' })
    }))
  })

  it('envía JSON y cabecera Content-Type en las peticiones POST', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ answer: 'ok', source: 'fallback' }))
    vi.stubGlobal('fetch', fetchMock)

    await api.coach({ message: 'hola' })

    const [, options] = fetchMock.mock.calls[0]
    expect(options.method).toBe('POST')
    expect(options.body).toBe(JSON.stringify({ message: 'hola' }))
    expect(options.headers['Content-Type']).toBe('application/json')
  })

  it('propaga el detail del backend cuando la respuesta falla', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      response({ detail: 'Demasiadas solicitudes de IA.' }, { ok: false, status: 429 })
    ))

    await expect(api.coach({ message: 'hola' })).rejects.toThrow('Demasiadas solicitudes de IA.')
  })

  it('usa las rutas personales autenticadas correctas', async () => {
    const fetchMock = vi.fn().mockResolvedValue(response([]))
    vi.stubGlobal('fetch', fetchMock)

    await api.routines()
    await api.workouts()
    await api.progressSummary()
    await api.createRoutine({ nombre: 'Rutina' })

    const paths = fetchMock.mock.calls.map(([path]) => path)
    expect(paths).toEqual([
      '/api/routines',
      '/api/workouts',
      '/api/progress/summary',
      '/api/routines'
    ])
    expect(fetchMock.mock.calls[3][1].method).toBe('POST')
  })

  it('emite sf:unauthorized cuando una petición responde 401', async () => {
    const listener = vi.fn()
    window.addEventListener('sf:unauthorized', listener)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      response({ detail: 'Sesión expirada.' }, { ok: false, status: 401 })
    ))

    await expect(api.routines()).rejects.toThrow('Sesión expirada.')
    expect(listener).toHaveBeenCalledTimes(1)
    window.removeEventListener('sf:unauthorized', listener)
  })

  it('devuelve null cuando el backend responde sin cuerpo', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
      json: async () => null,
      text: async () => ''
    }))

    await expect(api.health()).resolves.toBeNull()
  })
})
