import { describe, expect, it, vi } from 'vitest'
import {
  POSE_CONNECTIONS,
  angleDegrees,
  assessPose,
  jointAngles
} from '../services/poseMath'
import {
  POSE_VECTOR_LENGTH,
  PoseVectorError,
  extractPoseVector,
  normalizePoseVector,
  validatePoseVector
} from '../services/poseVector'
import { evaluateAsymmetry, createSquatCounter, SQUAT_STATES } from '../services/squatCounter'
import { stopStream } from '../services/camera'
import { createPoseSession, createFrameRecord } from '../services/poseDataset'

// Datos sintéticos: no representan personas reales ni sirven como verdad de
// entrenamiento. Solo verifican contratos y transiciones geométricas.
const syntheticPose = (overrides = {}) => Array.from({ length: 33 }, (_, index) => ({
  x: 0.2 + (index % 10) * 0.02,
  y: 0.2 + Math.floor(index / 10) * 0.03,
  z: 0,
  visibility: 0.99,
  ...(overrides[index] || {})
}))

const feedSquat = (counter, values, { start = 0, step = 100, left = null, right = null } = {}) => {
  let snapshot = null
  values.forEach((value, index) => {
    snapshot = counter.update({
      leftKnee: left ? left[index] : value,
      rightKnee: right ? right[index] : value,
      timestamp: start + index * step
    })
  })
  return snapshot
}

const FULL_REP = [165, 165, 150, 130, 110, 95, 90, 85, 95, 110, 125, 140, 150, 158, 165, 168]

it('corrige la geometria cuando el video no es cuadrado', () => {
  const hip = { x: 0.25, y: 0.75, z: 0 }
  const knee = { x: 0.5, y: 0.5, z: 0 }
  const ankle = { x: 0.75, y: 0.75, z: 0 }
  const pose = syntheticPose({ 23: hip, 25: knee, 27: ankle })

  expect(jointAngles(pose).leftKnee).toBeCloseTo(90)
  expect(jointAngles(pose, { aspectRatio: 2 }).leftKnee).toBeCloseTo(126.8699)
})

describe('vectorización de pose', () => {
  it('genera exactamente 99 valores en el orden oficial x,y,z por landmark', () => {
    const landmarks = syntheticPose({
      0: { x: 0.11, y: 0.22, z: 0.33 },
      23: { x: 0.44, y: 0.55, z: 0.66, visibility: 0.9 },
      32: { x: 0.77, y: 0.88, z: 0.99, visibility: 0.8 }
    })

    const vector = extractPoseVector(landmarks)

    expect(vector).toHaveLength(99)
    expect(POSE_VECTOR_LENGTH).toBe(99)
    expect(vector.slice(0, 3)).toEqual([0.11, 0.22, 0.33])
    expect(vector.slice(23 * 3, 23 * 3 + 3)).toEqual([0.44, 0.55, 0.66])
    expect(vector.slice(32 * 3, 32 * 3 + 3)).toEqual([0.77, 0.88, 0.99])
  })

  it('rechaza landmarks incompletos o con valores no finitos', () => {
    expect(() => extractPoseVector(syntheticPose().slice(0, 32))).toThrow(PoseVectorError)

    const missingZ = syntheticPose()
    delete missingZ[5].z
    expect(() => extractPoseVector(missingZ)).toThrow(PoseVectorError)

    const nanX = syntheticPose({ 10: { x: Number.NaN } })
    expect(() => extractPoseVector(nanX)).toThrow(PoseVectorError)

    const infiniteY = syntheticPose({ 12: { y: Number.POSITIVE_INFINITY } })
    expect(() => extractPoseVector(infiniteY)).toThrow(PoseVectorError)
  })

  it('validatePoseVector informa del motivo sin lanzar excepciones', () => {
    expect(validatePoseVector(new Array(99).fill(0)).valid).toBe(true)

    const short = validatePoseVector(new Array(98).fill(0))
    expect(short.valid).toBe(false)
    expect(short.errors.join(' ')).toContain('99')

    const invalid = validatePoseVector([...new Array(98).fill(0), Number.NaN])
    expect(invalid.valid).toBe(false)
    expect(invalid.errors.join(' ')).toMatch(/NaN|Infinity/)

    expect(validatePoseVector('no-es-un-vector').valid).toBe(false)
  })
})

describe('normalización', () => {
  it('es consistente ante traslación y cambio de escala', () => {
    const base = syntheticPose({
      11: { x: 0.4, y: 0.3 },
      12: { x: 0.6, y: 0.3 },
      23: { x: 0.4, y: 0.6 },
      24: { x: 0.6, y: 0.6 },
      25: { x: 0.4, y: 0.8 },
      26: { x: 0.6, y: 0.8 },
      27: { x: 0.4, y: 0.95 },
      28: { x: 0.6, y: 0.95 }
    })
    const moved = base.map((point) => ({
      ...point,
      x: 0.2 + point.x * 0.5,
      y: 0.1 + point.y * 0.5,
      z: point.z * 0.5
    }))

    const first = normalizePoseVector(extractPoseVector(base))
    const second = normalizePoseVector(extractPoseVector(moved))

    expect(first.normalized).toBe(true)
    expect(second.normalized).toBe(true)
    expect(first.vector).toHaveLength(99)
    first.vector.forEach((value, index) => {
      expect(value).toBeCloseTo(second.vector[index], 9)
    })

    // La cadera queda centrada: (0.4 - 0.5) / 0.3 y (0.6 - 0.5) / 0.3.
    expect(first.vector[23 * 3]).toBeCloseTo(-1 / 3, 9)
    expect(first.vector[24 * 3]).toBeCloseTo(1 / 3, 9)
  })

  it('no divide por cero cuando la escala corporal es nula', () => {
    const collapsed = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, z: 0, visibility: 1 }))
    const result = normalizePoseVector(extractPoseVector(collapsed))

    expect(result.normalized).toBe(false)
    expect(result.scale).toBe(0)
    expect(result.vector).toHaveLength(99)
    expect(result.vector.every((value) => Number.isFinite(value))).toBe(true)
    expect(result.vector.every((value) => value === 0)).toBe(true)
  })
})

describe('geometría y ángulos', () => {
  it('calcula ángulos rectos y degenerados sin inventar valores', () => {
    const a = { x: 0, y: 1, z: 0 }
    const b = { x: 0, y: 0, z: 0 }
    const c = { x: 1, y: 0, z: 0 }

    expect(angleDegrees(a, b, c)).toBeCloseTo(90, 6)
    expect(angleDegrees(a, b, { x: 0, y: -1, z: 0 })).toBeCloseTo(180, 6)
    expect(angleDegrees(a, b, a)).toBeCloseTo(0, 6)
    expect(angleDegrees(a, b, b)).toBeNull()
    expect(angleDegrees(a, { x: Number.NaN, y: 0, z: 0 }, c)).toBeNull()
  })

  it('calcula los ángulos de rodilla desde landmarks sintéticos', () => {
    const landmarks = syntheticPose({
      23: { x: 0, y: 0, z: 0 },
      25: { x: 0, y: 1, z: 0 },
      27: { x: 1, y: 1, z: 0 },
      24: { x: 1, y: 0, z: 0 },
      26: { x: 1, y: 1, z: 0 },
      28: { x: 2, y: 1, z: 0 }
    })

    const angles = jointAngles(landmarks)
    expect(angles.leftKnee).toBeCloseTo(90, 6)
    expect(angles.rightKnee).toBeCloseTo(90, 6)
  })

  it('marca visibilidad insuficiente en articulaciones clave', () => {
    const low = syntheticPose({ 25: { visibility: 0.1 }, 26: { visibility: 0.1 } })
    const assessment = assessPose(low)
    expect(assessment.detected).toBe(true)
    expect(assessment.lowVisibility).toBe(true)
    expect(assessment.missing).toContain(25)
    expect(assessment.missing).toContain(26)

    const absent = assessPose(null)
    expect(absent.detected).toBe(false)
    expect(absent.message).toMatch(/Sin persona/i)
  })

  it('separa asimetría geométrica del conteo de repeticiones', () => {
    expect(evaluateAsymmetry(90, 110, 12)).toMatchObject({ available: true, flagged: true })
    expect(evaluateAsymmetry(100, 104, 12).flagged).toBe(false)
    expect(evaluateAsymmetry(null, 100).available).toBe(false)
  })
})

describe('máquina de estados de sentadilla', () => {
  it('cuenta una sentadilla completa y no la duplica', () => {
    const counter = createSquatCounter()
    const snapshot = feedSquat(counter, FULL_REP)

    expect(snapshot.reps).toBe(1)
    expect([SQUAT_STATES.COMPLETED, SQUAT_STATES.READY]).toContain(snapshot.state)

    const after = counter.update({ leftKnee: 165, rightKnee: 165, timestamp: 2000 })
    expect(after.reps).toBe(1)
  })

  it('no duplica el conteo por oscilaciones alrededor del umbral inferior', () => {
    const counter = createSquatCounter()
    const oscillating = [
      165, 165, 150, 130, 110, 95, 90, 85,
      130, 140, 95, 90, 85,
      95, 110, 140, 150, 158, 165, 168, 165
    ]
    const snapshot = feedSquat(counter, oscillating)

    expect(snapshot.reps).toBe(1)
  })

  it('tolera una pérdida temporal de detección sin perder la fase', () => {
    const counter = createSquatCounter()
    feedSquat(counter, [165, 165, 150, 130, 110, 95, 90, 85], { step: 100 })

    const lost = counter.update({ detected: false, timestamp: 800 })
    expect(lost.state).toBe(SQUAT_STATES.BOTTOM)

    const recovered = counter.update({ leftKnee: 95, rightKnee: 95, timestamp: 900 })
    expect(recovered.state).toBe(SQUAT_STATES.BOTTOM)

    const completion = feedSquat(counter, [100, 110, 125, 140, 150, 158, 165, 168], { start: 1000 })
    expect(completion.reps).toBe(1)
  })

  it('reinicia la fase tras una pérdida prolongada y conserva las repeticiones', () => {
    const counter = createSquatCounter()
    feedSquat(counter, FULL_REP, { step: 100 })
    expect(counter.reps).toBe(1)

    const lost = counter.update({ detected: false, timestamp: 5000 })
    expect(lost.state).toBe(SQUAT_STATES.NO_DETECTION)
    expect(lost.reps).toBe(1)

    const recovered = counter.update({ leftKnee: 95, rightKnee: 95, timestamp: 5100 })
    expect(recovered.state).toBe(SQUAT_STATES.READY)
    expect(recovered.reps).toBe(1)
  })

  it('permite reiniciar el contador de forma explícita', () => {
    const counter = createSquatCounter()
    feedSquat(counter, FULL_REP)
    expect(counter.reps).toBe(1)

    const reset = counter.reset()
    expect(reset.reps).toBe(0)
    expect(reset.state).toBe(SQUAT_STATES.NO_DETECTION)
    expect(counter.reps).toBe(0)
  })

  it('permite configurar umbrales experimentales', () => {
    const counter = createSquatCounter({ descendingAngle: 155, bottomAngle: 110, ascendingAngle: 130, smoothingAlpha: 1 })
    const snapshot = feedSquat(counter, [170, 150, 120, 100, 120, 140, 165])
    expect(counter.config.descendingAngle).toBe(155)
    expect(snapshot.reps).toBe(1)
  })
})

describe('liberación de cámara', () => {
  it('detiene todas las pistas del stream', () => {
    const first = { stop: vi.fn() }
    const second = { stop: vi.fn() }
    const video = { srcObject: { id: 'stream' } }
    stopStream({ getTracks: () => [first, second] }, video)

    expect(first.stop).toHaveBeenCalledOnce()
    expect(second.stop).toHaveBeenCalledOnce()
    expect(video.srcObject).toBeNull()
  })

  it('es idempotente si ya no hay stream', () => {
    expect(() => stopStream(null, { srcObject: null })).not.toThrow()
  })
})

describe('preparación del dataset', () => {
  it('crea una muestra con vector 99, normalizado, visibilidad y etiquetas nulas', () => {
    const landmarks = syntheticPose({
      11: { x: 0.4, y: 0.3 },
      12: { x: 0.6, y: 0.3 },
      23: { x: 0.4, y: 0.6 },
      24: { x: 0.6, y: 0.6 }
    })
    const record = createFrameRecord({
      frameIndex: 3,
      timeMs: 450,
      landmarks,
      angles: { leftKnee: 91.4, rightKnee: 92.1 },
      detection: { detected: true, lowVisibility: false, visibility: 0.99 },
      counter: { state: SQUAT_STATES.READY, reps: 2, averageKnee: 91.75 },
      mirrored: true
    })

    expect(record.frame_index).toBe(3)
    expect(record.time_s).toBe(0.45)
    expect(record.landmarks).toHaveLength(33)
    expect(record.vector).toHaveLength(99)
    expect(record.normalized_vector).toHaveLength(99)
    expect(record.visibility).toHaveLength(33)
    expect(record.labels).toEqual({ technique: null, source: 'none' })
    expect(record.normalization.preprocessing_version).toMatch(/3a/)
  })

  it('la sesión no persiste nada hasta que se serializa explícitamente', () => {
    const session = createPoseSession({ exercise: 'sentadilla', now: () => 1000 })
    expect(session.size).toBe(0)

    const landmarks = syntheticPose()
    const record = createFrameRecord({
      frameIndex: 0,
      timeMs: 0,
      landmarks,
      angles: {},
      detection: { detected: true, lowVisibility: false, visibility: 0.9 },
      counter: { state: SQUAT_STATES.READY, reps: 0, averageKnee: null }
    })
    session.addFrame(record)

    const exported = session.toJSON()
    expect(exported.frame_count).toBe(1)
    expect(exported.exercise).toBe('sentadilla')
    expect(exported.frames[0].vector).toHaveLength(99)
    expect(exported.labels_policy).toMatch(/Sin etiquetas humanas/)
  })
})

describe('conexiones del esqueleto', () => {
  it('solo referencia índices válidos de MediaPipe', () => {
    POSE_CONNECTIONS.forEach(([from, to]) => {
      expect(from).toBeGreaterThanOrEqual(0)
      expect(from).toBeLessThan(33)
      expect(to).toBeGreaterThanOrEqual(0)
      expect(to).toBeLessThan(33)
    })
  })
})
