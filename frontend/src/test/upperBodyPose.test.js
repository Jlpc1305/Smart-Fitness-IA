// Pruebas del modo diagnóstico de tren superior.
//
// Los landmarks son sintéticos: verifican contratos geométricos y de
// vectorización, no la precisión real de MediaPipe.

import { describe, expect, it } from 'vitest'
import { PoseVectorError } from '../services/poseVector'
import { PREPROCESSING_VERSION } from '../services/poseVector'
import { createUpperBodyFrameRecord } from '../services/poseDataset'
import {
  UPPER_BODY_LANDMARK_INDICES,
  UPPER_BODY_VECTOR_LENGTH,
  assessUpperBody,
  extractUpperBodyVector,
  extractUpperBodyVisibility,
  upperBodyAngles
} from '../services/upperBodyPose'

const basePose = (overrides = {}) => {
  const defaults = {
    0: { x: 0.5, y: 0.2, z: 0, visibility: 0.99 },
    11: { x: 0.4, y: 0.3, z: 0, visibility: 0.99 },
    12: { x: 0.6, y: 0.3, z: 0, visibility: 0.99 },
    13: { x: 0.4, y: 0.45, z: 0, visibility: 0.99 },
    14: { x: 0.6, y: 0.45, z: 0, visibility: 0.99 },
    15: { x: 0.4, y: 0.6, z: 0, visibility: 0.99 },
    16: { x: 0.6, y: 0.6, z: 0, visibility: 0.99 },
    23: { x: 0.42, y: 0.7, z: 0, visibility: 0.8 },
    24: { x: 0.58, y: 0.7, z: 0, visibility: 0.8 }
  }

  return Array.from({ length: 33 }, (_, index) => ({
    x: 0.5,
    y: 0.5,
    z: 0,
    // Las piernas quedan por debajo del umbral a propósito: el diagnóstico no
    // debe exigirlas.
    visibility: 0.1,
    ...(defaults[index] || {}),
    ...(overrides[index] || {})
  }))
}

const withLegsOutOfFrame = () => {
  const landmarks = basePose()
  for (let index = 25; index <= 32; index += 1) {
    landmarks[index] = { x: Number.NaN, y: Number.NaN, z: Number.NaN, visibility: 0.05 }
  }
  return landmarks
}

describe('ángulos de codo del modo diagnóstico', () => {
  it('devuelve ~180° con el brazo extendido', () => {
    const angles = upperBodyAngles(basePose({
      11: { x: 0.4, y: 0.3 },
      13: { x: 0.4, y: 0.45 },
      15: { x: 0.4, y: 0.6 }
    }))

    expect(angles.leftElbow).toBeCloseTo(180, 6)
    expect(angles.rightElbow).toBeCloseTo(180, 6)
  })

  it('reduce el ángulo al flexionar el codo', () => {
    const landmarks = basePose({
      11: { x: 0, y: 1 },
      13: { x: 0, y: 0 },
      15: { x: 1, y: 0 },
      12: { x: 1, y: 0 },
      14: { x: 1, y: 1 },
      16: { x: 2, y: 1 }
    })

    const angles = upperBodyAngles(landmarks)
    expect(angles.leftElbow).toBeCloseTo(90, 6)
    expect(angles.rightElbow).toBeCloseTo(90, 6)
  })

  it('no inventa el ángulo si un punto requerido no es visible', () => {
    const leftHidden = upperBodyAngles(basePose({ 15: { visibility: 0.2 } }))
    expect(leftHidden.leftElbow).toBeNull()
    expect(leftHidden.rightElbow).toBeCloseTo(180, 6)

    const rightMissing = basePose()
    rightMissing[16] = { x: Number.NaN, y: 0.6, z: 0, visibility: 0.99 }
    const angles = upperBodyAngles(rightMissing)
    expect(angles.rightElbow).toBeNull()
  })

  it('tolera un frame sin los 33 landmarks', () => {
    expect(upperBodyAngles(null)).toEqual({ leftElbow: null, rightElbow: null })
    expect(upperBodyAngles(basePose().slice(0, 11))).toEqual({ leftElbow: null, rightElbow: null })
  })

  it('calcula ángulos de torso sin piernas visibles', () => {
    const angles = upperBodyAngles(withLegsOutOfFrame())
    expect(angles.leftElbow).toBeCloseTo(180, 6)
    expect(angles.rightElbow).toBeCloseTo(180, 6)
  })
})

describe('evaluación de visibilidad del tren superior', () => {
  it('considera suficiente el torso aunque las piernas estén fuera del encuadre', () => {
    const assessment = assessUpperBody(withLegsOutOfFrame())

    expect(assessment.detected).toBe(true)
    expect(assessment.lowVisibility).toBe(false)
    expect(assessment.enoughVisible).toBe(true)
    expect(assessment.anglesReady).toBe(true)
    expect(assessment.missingRequired).toEqual([])
  })

  it('marca visibilidad insuficiente y enumera los puntos ausentes', () => {
    const assessment = assessUpperBody(basePose({
      13: { visibility: 0.2 },
      16: { visibility: 0.1 }
    }))

    expect(assessment.detected).toBe(true)
    expect(assessment.lowVisibility).toBe(true)
    expect(assessment.enoughVisible).toBe(false)
    expect(assessment.anglesReady).toBe(false)
    expect(assessment.missingRequired).toContain(13)
    expect(assessment.missingRequired).toContain(16)
    expect(assessment.message).toMatch(/Codo izq\./)
  })

  it('no declara pose detectada sin landmarks', () => {
    const assessment = assessUpperBody(null)
    expect(assessment.detected).toBe(false)
    expect(assessment.anglesReady).toBe(false)
    expect(assessment.message).toMatch(/Sin persona/i)
  })
})

describe('vector independiente de tren superior', () => {
  it('contiene 21 valores en el orden documentado de 7 landmarks', () => {
    const landmarks = basePose({
      0: { x: 0.11, y: 0.12, z: 0.13 },
      11: { x: 0.21, y: 0.22, z: 0.23 },
      12: { x: 0.31, y: 0.32, z: 0.33 },
      13: { x: 0.41, y: 0.42, z: 0.43 },
      14: { x: 0.51, y: 0.52, z: 0.53 },
      15: { x: 0.61, y: 0.62, z: 0.63 },
      16: { x: 0.71, y: 0.72, z: 0.73 }
    })

    const vector = extractUpperBodyVector(landmarks)

    expect(UPPER_BODY_VECTOR_LENGTH).toBe(21)
    expect(vector).toHaveLength(21)
    expect(UPPER_BODY_LANDMARK_INDICES).toEqual([0, 11, 12, 13, 14, 15, 16])
    expect(vector.slice(0, 3)).toEqual([0.11, 0.12, 0.13])
    expect(vector.slice(3, 6)).toEqual([0.21, 0.22, 0.23])
    expect(vector.slice(18, 21)).toEqual([0.71, 0.72, 0.73])
  })

  it('lanza un error específico y nunca rellena con ceros', () => {
    const missing = basePose()
    missing[13] = { x: Number.NaN, y: 0.45, z: 0, visibility: 0.99 }

    try {
      extractUpperBodyVector(missing)
      throw new Error('Se esperaba PoseVectorError')
    } catch (error) {
      expect(error).toBeInstanceOf(PoseVectorError)
      expect(error.code).toBe('MISSING_UPPER_BODY_LANDMARK')
    }

    expect(() => extractUpperBodyVector(null)).toThrow(PoseVectorError)
  })

  it('extrae las visibilidades de los 7 puntos del vector', () => {
    const visibility = extractUpperBodyVisibility(basePose({ 0: { visibility: 1.4 } }))
    expect(visibility).toHaveLength(7)
    expect(visibility[0]).toBe(1)
    expect(visibility[6]).toBeCloseTo(0.99, 6)
  })
})

describe('muestra de dataset del modo diagnóstico', () => {
  it('incluye vector de 99 solo cuando los 33 landmarks son finitos', () => {
    const record = createUpperBodyFrameRecord({
      frameIndex: 1,
      timeMs: 250,
      landmarks: basePose(),
      angles: { leftElbow: 180, rightElbow: 179.5 },
      detection: { detected: true, lowVisibility: false, anglesReady: true, visibility: 0.99, visibleCount: 9 }
    })

    expect(record.mode).toBe('upper_body')
    expect(record.upper_body.vector).toHaveLength(21)
    expect(record.upper_body.visibility).toHaveLength(7)
    expect(record.vector).toHaveLength(99)
    expect(record.normalized_vector).toHaveLength(99)
    expect(record.visibility).toHaveLength(33)
    expect(record.angles.left_elbow).toBe(180)
    expect(record.normalization.preprocessing_version).toBe(PREPROCESSING_VERSION)
  })

  it('deja el vector de 99 en null si faltan las piernas, sin rellenar ceros', () => {
    const record = createUpperBodyFrameRecord({
      frameIndex: 2,
      timeMs: 400,
      landmarks: withLegsOutOfFrame(),
      angles: { leftElbow: 180, rightElbow: 180 },
      detection: { detected: true, lowVisibility: false, anglesReady: true, visibility: 0.99, visibleCount: 9 }
    })

    expect(record.upper_body.vector).toHaveLength(21)
    expect(record.vector).toBeNull()
    expect(record.normalized_vector).toBeNull()
    expect(record.visibility).toBeNull()
    expect(record.normalization.applied).toBe(false)
    expect(record.normalization.reason).toBe('full_body_landmarks_unavailable')
    expect(record.landmarks[25].x).toBeNull()
  })

  it('propaga el error si falta un punto obligatorio del tren superior', () => {
    const landmarks = basePose()
    landmarks[11] = { x: Number.NaN, y: 0.3, z: 0, visibility: 0.99 }

    expect(() => createUpperBodyFrameRecord({
      frameIndex: 0,
      timeMs: 0,
      landmarks,
      angles: {},
      detection: {}
    })).toThrow(PoseVectorError)
  })
})
