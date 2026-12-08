import React from 'react'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Technique from '../pages/Technique'

const {
  openCameraMock,
  stopStreamMock,
  closePoseLandmarkerMock,
  getPoseLandmarkerMock,
  detectLandmarksMock
} = vi.hoisted(() => ({
  openCameraMock: vi.fn(),
  stopStreamMock: vi.fn(),
  closePoseLandmarkerMock: vi.fn(),
  getPoseLandmarkerMock: vi.fn(),
  detectLandmarksMock: vi.fn()
}))

vi.mock('../context/AppContext', () => ({
  useApp: () => ({
    routine: { ejercicios: [{ nombre: 'Sentadilla' }] },
    dataMode: 'demo'
  })
}))

vi.mock('../services/camera', () => ({
  openCamera: (...args) => openCameraMock(...args),
  stopStream: (...args) => stopStreamMock(...args)
}))

vi.mock('../services/pose', () => ({
  getPoseLandmarker: (...args) => getPoseLandmarkerMock(...args),
  detectLandmarks: (...args) => detectLandmarksMock(...args),
  getLandmarkerDelegate: () => 'GPU',
  closePoseLandmarker: (...args) => closePoseLandmarkerMock(...args)
}))

describe('pantalla de análisis continuo', () => {
  beforeEach(() => {
    openCameraMock.mockReset()
    stopStreamMock.mockReset()
    closePoseLandmarkerMock.mockReset()
    getPoseLandmarkerMock.mockReset()
    detectLandmarksMock.mockReset()
    // jsdom no implementa reproducción de video ni canvas 2D.
    vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockResolvedValue()
    vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    vi.spyOn(window.HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('no permite iniciar el análisis sin cámara y distingue el ejemplo demo', async () => {
    const user = userEvent.setup()
    const { container } = render(<Technique />)

    expect(screen.getByRole('heading', { name: /Análisis de Técnica/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Iniciar análisis/i })).toBeDisabled()
    expect(container.querySelector('.pose-overlay')).toBeNull()
    expect(container.querySelector('.pose-canvas')).toBeNull()

    await user.click(screen.getByRole('button', { name: /Ver ejemplo demo/i }))
    expect(screen.getByText('DEMO ILUSTRATIVO')).toBeInTheDocument()
    expect(screen.getByText(/No es una precisión de modelo/i)).toBeInTheDocument()
  })

  it('usa un video local sin encender la camara y lo libera al quitarlo', async () => {
    const user = userEvent.setup()
    const createObjectURL = vi.fn(() => 'blob:sentadilla')
    const revokeObjectURL = vi.fn()
    vi.stubGlobal('URL', Object.assign(class extends URL {}, { createObjectURL, revokeObjectURL }))
    const { container } = render(<Technique />)
    const file = new File(['video'], 'sentadilla.mp4', { type: 'video/mp4' })

    await user.upload(screen.getByLabelText(/Subir video de sentadilla/), file)
    const video = container.querySelector('video')
    expect(video).toHaveAttribute('src', 'blob:sentadilla')
    expect(screen.getByRole('button', { name: /Iniciar an.lisis/ })).toBeDisabled()
    Object.defineProperty(video, 'duration', { value: 2 })
    fireEvent.loadedMetadata(video)
    expect(screen.getByRole('button', { name: /Iniciar an\u00e1lisis/ })).toBeEnabled()
    expect(openCameraMock).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: /Quitar video/ }))
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:sentadilla')
    expect(container.querySelector('video')).toBeNull()
  })

  it('procesa los instantes fijos del archivo sin iniciar la reproduccion', async () => {
    const user = userEvent.setup()
    vi.stubGlobal('URL', Object.assign(class extends URL {}, {
      createObjectURL: vi.fn(() => 'blob:muestra'),
      revokeObjectURL: vi.fn()
    }))
    getPoseLandmarkerMock.mockResolvedValue({})
    detectLandmarksMock.mockReturnValue({ landmarks: null })
    let requestFrame
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback) => {
      requestFrame = callback
      return 1
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {})
    const { container } = render(<Technique />)
    await user.upload(screen.getByLabelText(/Subir video de sentadilla/),
      new File(['muestra'], 'muestra.mp4', { type: 'video/mp4' }))
    const video = container.querySelector('video')
    Object.defineProperties(video, {
      duration: { value: 0.15 },
      readyState: { value: 4 }
    })
    fireEvent.loadedMetadata(video)
    await user.click(screen.getByRole('button', { name: /Iniciar an.lisis/ }))

    for (let index = 0; index < 3; index += 1) {
      await act(async () => requestFrame())
    }

    const timestamps = detectLandmarksMock.mock.calls.map(([, , time]) => time)
    expect(timestamps).toHaveLength(3)
    expect(timestamps[0]).toBe(0)
    expect(timestamps[1]).toBeCloseTo(1000 / 15)
    expect(timestamps[2]).toBeCloseTo(2000 / 15)
    expect(video.play).not.toHaveBeenCalled()
    expect(screen.getByRole('progressbar', { name: 'Progreso del video' })).toHaveAttribute('value', '100')

    let filename
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      filename = this.download
    })
    await user.click(screen.getByRole('button', { name: 'Descargar resultados' }))
    expect(filename).toBe('smartfitness-resultados-video.json')

  })

  it('activa la cámara y libera las pistas al detenerla', async () => {
    const track = { stop: vi.fn() }
    openCameraMock.mockResolvedValue({ getTracks: () => [track] })
    const user = userEvent.setup()

    render(<Technique />)
    await user.click(screen.getByRole('button', { name: /Activar cámara/i }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Detener cámara/i })).toBeInTheDocument()
    })

    await user.click(screen.getByRole('button', { name: /Detener cámara/i }))
    expect(stopStreamMock).toHaveBeenCalled()
    expect(closePoseLandmarkerMock).toHaveBeenCalled()
  })

  it('cambia entre sentadillas y diagnóstico de tren superior sin alterar el modo previo', async () => {
    const user = userEvent.setup()
    render(<Technique />)

    const squatButton = screen.getByRole('button', { name: /Sentadillas.*Cuerpo completo/i })
    const upperButton = screen.getByRole('button', { name: /Tren superior.*Diagnóstico/i })
    expect(squatButton).toHaveAttribute('aria-pressed', 'true')
    expect(upperButton).toHaveAttribute('aria-pressed', 'false')
    expect(screen.queryByRole('heading', { name: /Diagnóstico MediaPipe/i })).toBeNull()
    expect(screen.getByRole('button', { name: /Reiniciar conteo/i })).toBeInTheDocument()

    await user.click(upperButton)

    expect(upperButton).toHaveAttribute('aria-pressed', 'true')
    expect(squatButton).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByRole('heading', { name: /Diagnóstico MediaPipe/i })).toBeInTheDocument()
    expect(screen.getByText(/Codo izquierdo/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Reiniciar conteo/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /Ver ejemplo demo/i })).toBeNull()

    await user.click(squatButton)

    expect(squatButton).toHaveAttribute('aria-pressed', 'true')
    expect(screen.queryByRole('heading', { name: /Diagnóstico MediaPipe/i })).toBeNull()
    expect(screen.getByRole('button', { name: /Reiniciar conteo/i })).toBeInTheDocument()
  })

  it('responde a pausar, reanudar y detener el análisis', async () => {
    openCameraMock.mockResolvedValue({ getTracks: () => [{ stop: vi.fn() }] })
    const user = userEvent.setup()

    render(<Technique />)
    await user.click(screen.getByRole('button', { name: /Activar cámara/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Iniciar análisis/i })).toBeEnabled()
    })

    await user.click(screen.getByRole('button', { name: /Iniciar análisis/i }))
    expect(screen.getByRole('button', { name: /^Pausar$/i })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^Pausar$/i }))
    expect(screen.getByRole('button', { name: /^Reanudar$/i })).toBeInTheDocument()
    expect(screen.getAllByText('ANÁLISIS EN PAUSA').length).toBeGreaterThan(0)

    await user.click(screen.getByRole('button', { name: /^Reanudar$/i }))
    expect(screen.getByRole('button', { name: /^Pausar$/i })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Detener análisis/i }))
    expect(screen.getByRole('button', { name: /Iniciar análisis/i })).toBeInTheDocument()
    expect(closePoseLandmarkerMock).toHaveBeenCalled()
  })

  it('muestra el error técnico si el modelo no se inicializa', async () => {
    openCameraMock.mockResolvedValue({ getTracks: () => [{ stop: vi.fn() }] })
    getPoseLandmarkerMock.mockRejectedValue(new Error('No se pudo cargar el modelo de MediaPipe'))
    vi.spyOn(window.HTMLMediaElement.prototype, 'readyState', 'get').mockReturnValue(3)

    let rafCallback = null
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback) => {
      rafCallback = callback
      return 1
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {})

    const user = userEvent.setup()
    render(<Technique />)

    await user.click(screen.getByRole('button', { name: /Tren superior.*Diagnóstico/i }))
    await user.click(screen.getByRole('button', { name: /Activar cámara/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Iniciar análisis/i })).toBeEnabled()
    })

    await user.click(screen.getByRole('button', { name: /Iniciar análisis/i }))
    expect(rafCallback).toBeTypeOf('function')

    await act(async () => {
      await rafCallback(0)
    })

    await waitFor(() => {
      expect(screen.getAllByText('No se pudo cargar el modelo de MediaPipe').length).toBeGreaterThan(0)
    })
    expect(screen.getByText('Error de inicialización')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Reanudar$/i })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Detener análisis/i }))
  })

  it('distingue un error de inferencia de un fallo de inicialización', async () => {
    openCameraMock.mockResolvedValue({ getTracks: () => [{ stop: vi.fn() }] })
    getPoseLandmarkerMock.mockResolvedValue({})
    detectLandmarksMock.mockImplementation(() => {
      const error = new Error('Error de inferencia de MediaPipe: WebGL context lost')
      error.code = 'INFERENCE_ERROR'
      throw error
    })
    vi.spyOn(window.HTMLMediaElement.prototype, 'readyState', 'get').mockReturnValue(3)

    let rafCallback = null
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback) => {
      rafCallback = callback
      return 1
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {})

    const user = userEvent.setup()
    render(<Technique />)

    await user.click(screen.getByRole('button', { name: /Tren superior.*Diagnóstico/i }))
    await user.click(screen.getByRole('button', { name: /Activar cámara/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Iniciar análisis/i })).toBeEnabled()
    })

    await user.click(screen.getByRole('button', { name: /Iniciar análisis/i }))
    await act(async () => {
      await rafCallback(0)
    })

    await waitFor(() => {
      expect(screen.getAllByText(/WebGL context lost/).length).toBeGreaterThan(0)
    })
    expect(screen.getAllByText('Error de inferencia').length).toBeGreaterThan(0)
    expect(screen.getByText(/Inicializado/)).toBeInTheDocument()
    expect(screen.queryByText('Error de inicialización')).toBeNull()

    await user.click(screen.getByRole('button', { name: /Detener análisis/i }))
  })
})
