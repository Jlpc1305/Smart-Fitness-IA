// Comprueba que los fallos de inferencia se informan con su causa real y no se
// confunden con errores de WASM, modelo o inicialización.
import { describe, expect, it } from 'vitest'
import { detectLandmarks, MediaPipeSetupError } from '../services/pose'

const landmark = { x: 0.5, y: 0.5, z: 0, visibility: 0.9 }

describe('errores de inferencia de MediaPipe', () => {
  it('devuelve null cuando no hay persona en el frame', () => {
    const detector = { detectForVideo: () => ({ landmarks: [] }) }
    expect(detectLandmarks(detector, {}, 1000)).toEqual({
      landmarks: null,
      worldLandmarks: null
    })
  })

  it('etiqueta el fallo de detectForVideo como INFERENCE_ERROR con la causa', () => {
    const cause = new Error('WebGL context lost')
    const detector = {
      detectForVideo: () => {
        throw cause
      }
    }

    let error = null
    try {
      detectLandmarks(detector, {}, 1000)
    } catch (caught) {
      error = caught
    }

    expect(error).toBeInstanceOf(MediaPipeSetupError)
    expect(error.code).toBe('INFERENCE_ERROR')
    expect(error.message).toContain('Error de inferencia de MediaPipe')
    expect(error.message).toContain('WebGL context lost')
    expect(error.cause).toBe(cause)
  })

  it('no invade la causa con un detector o video ausente', () => {
    for (const [detector, video] of [[null, {}], [{}, null]]) {
      let error = null
      try {
        detectLandmarks(detector, video, 1000)
      } catch (caught) {
        error = caught
      }
      expect(error?.code).toBe('INFERENCE_ERROR')
    }
  })

  it('propaga los 33 landmarks y el worldLandmark de la primera persona', () => {
    const landmarks = Array.from({ length: 33 }, () => landmark)
    const worldLandmarks = Array.from({ length: 33 }, () => landmark)
    const detector = {
      detectForVideo: () => ({ landmarks: [landmarks], worldLandmarks: [worldLandmarks] })
    }

    expect(detectLandmarks(detector, {}, 1000)).toEqual({ landmarks, worldLandmarks })
  })
})
