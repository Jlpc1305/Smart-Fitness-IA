// Vectorización y normalización de los 33 landmarks de MediaPipe Pose.
//
// Contrato del vector: 33 puntos × (x, y, z) = 99 números en el orden oficial
// `LANDMARK_NAMES`. Se usan los landmarks normalizados de imagen, NO los
// worldLandmarks: mezclarlos sin transformación produciría un vector incoherente.

import { LANDMARK, LANDMARK_NAMES, POSE_LANDMARK_COUNT, isFiniteNumber } from './poseMath'

export const POSE_VECTOR_LENGTH = POSE_LANDMARK_COUNT * 3
export const PREPROCESSING_VERSION = 'pose-vector-3a.1'

// Normalización experimental: centrar en la cadera y escalar con la distancia
// hombro-cadera (eje Y/X). El eje Z se centra y se escala con el mismo factor,
// pero sigue siendo profundidad relativa de imagen, no una medida métrica.
export const DEFAULT_NORMALIZATION = Object.freeze({
  centerIndices: Object.freeze([LANDMARK.LEFT_HIP, LANDMARK.RIGHT_HIP]),
  shoulderIndices: Object.freeze([LANDMARK.LEFT_SHOULDER, LANDMARK.RIGHT_SHOULDER]),
  hipIndices: Object.freeze([LANDMARK.LEFT_HIP, LANDMARK.RIGHT_HIP]),
  useZForScale: false,
  epsilon: 1e-6
})

export class PoseVectorError extends Error {
  constructor(message, code) {
    super(message)
    this.name = 'PoseVectorError'
    this.code = code
  }
}

const coordinateAt = (vector, landmarkIndex) => {
  const offset = landmarkIndex * 3
  return [vector[offset], vector[offset + 1], vector[offset + 2]]
}

const midpoint = (vector, indices) => {
  const points = indices.map((index) => coordinateAt(vector, index))
  return [0, 1, 2].map((axis) => (
    points.reduce((sum, point) => sum + point[axis], 0) / points.length
  ))
}

const distance = (a, b, useZ) => (
  Math.hypot(
    a[0] - b[0],
    a[1] - b[1],
    useZ ? a[2] - b[2] : 0
  )
)

/**
 * Valida un vector de 99 valores sin lanzar excepciones.
 * Devuelve siempre un objeto para poder mostrar el motivo en la interfaz.
 */
export function validatePoseVector(vector) {
  const errors = []

  if (!Array.isArray(vector)) {
    return { valid: false, errors: ['El vector debe ser un arreglo de números.'] }
  }

  if (vector.length !== POSE_VECTOR_LENGTH) {
    errors.push(`Se esperaban ${POSE_VECTOR_LENGTH} valores (33 landmarks × 3) y se recibieron ${vector.length}.`)
  }

  const invalid = []
  vector.forEach((value, index) => {
    if (!isFiniteNumber(value)) invalid.push(index)
  })

  if (invalid.length) {
    const preview = invalid.slice(0, 8).join(', ')
    errors.push(`Hay ${invalid.length} valores ausentes, NaN o Infinity (índices: ${preview}${invalid.length > 8 ? '…' : ''}).`)
  }

  return { valid: errors.length === 0, errors }
}

/**
 * Convierte 33 landmarks en el vector plano de 99 valores.
 * Lanza PoseVectorError si la entrada está incompleta o contiene valores no
 * finitos: nunca rellena huecos con ceros porque eso simularía una pose.
 */
export function extractPoseVector(landmarks) {
  if (!Array.isArray(landmarks)) {
    throw new PoseVectorError('Los landmarks deben ser un arreglo.', 'NOT_ARRAY')
  }
  if (landmarks.length !== POSE_LANDMARK_COUNT) {
    throw new PoseVectorError(
      `Se esperaban ${POSE_LANDMARK_COUNT} landmarks y se recibieron ${landmarks.length}.`,
      'WRONG_LANDMARK_COUNT'
    )
  }

  const vector = new Array(POSE_VECTOR_LENGTH)

  for (let index = 0; index < POSE_LANDMARK_COUNT; index += 1) {
    const point = landmarks[index]
    if (!point || typeof point !== 'object') {
      throw new PoseVectorError(`Falta el landmark ${index} (${LANDMARK_NAMES[index]}).`, 'MISSING_LANDMARK')
    }

    const coordinates = [point.x, point.y, point.z]
    for (let axis = 0; axis < 3; axis += 1) {
      if (!isFiniteNumber(coordinates[axis])) {
        throw new PoseVectorError(
          `El landmark ${index} (${LANDMARK_NAMES[index]}) tiene un valor inválido en ${['x', 'y', 'z'][axis]}.`,
          'INVALID_COORDINATE'
        )
      }
      vector[index * 3 + axis] = coordinates[axis]
    }
  }

  return vector
}

/**
 * Extrae las 33 visibilidades en el mismo orden que los landmarks.
 * Un valor ausente se representa como 0 (sin visibilidad), no como 1.
 */
export function extractVisibilityVector(landmarks) {
  if (!Array.isArray(landmarks) || landmarks.length !== POSE_LANDMARK_COUNT) {
    throw new PoseVectorError(
      `Se esperaban ${POSE_LANDMARK_COUNT} landmarks para extraer visibilidades.`,
      'WRONG_LANDMARK_COUNT'
    )
  }

  return landmarks.map((point, index) => {
    if (!point || typeof point !== 'object' || !isFiniteNumber(point.visibility)) {
      throw new PoseVectorError(
        `El landmark ${index} (${LANDMARK_NAMES[index]}) no tiene visibilidad numérica.`,
        'INVALID_VISIBILITY'
      )
    }
    return Math.max(0, Math.min(1, point.visibility))
  })
}

function resolveScale(vector, config) {
  const shoulderMid = midpoint(vector, config.shoulderIndices)
  const hipMid = midpoint(vector, config.hipIndices)
  const torso = distance(shoulderMid, hipMid, config.useZForScale)
  if (torso >= config.epsilon) return { scale: torso, source: 'torso' }

  // Respaldo: anchura de cadera. Solo se usa si el torso degenera (por ejemplo,
  // una persona tumbada o un recorte parcial).
  const hipWidth = distance(
    coordinateAt(vector, LANDMARK.LEFT_HIP),
    coordinateAt(vector, LANDMARK.RIGHT_HIP),
    config.useZForScale
  )
  if (hipWidth >= config.epsilon) return { scale: hipWidth, source: 'hip-width' }

  return { scale: 0, source: 'none' }
}

/**
 * Normaliza un vector de 99 valores.
 *
 * Devuelve `{ vector, normalized, scale, center, scaleSource, preprocessingVersion }`.
 * - Centra X/Y/Z en el punto medio de la cadera.
 * - Escala por la distancia hombro-cadera (o anchura de cadera como respaldo).
 * - Si la escala es cero devuelve el vector centrado con `normalized: false` y
 *   `scale: 0`, sin dividir ni generar NaN.
 *
 * Limitación: reduce traslación y tamaño aparente, pero no corrige por sí sola
 * la perspectiva, la rotación del cuerpo ni la distorsión de la lente.
 */
export function normalizePoseVector(vector, options = {}) {
  const validation = validatePoseVector(vector)
  if (!validation.valid) {
    throw new PoseVectorError(validation.errors.join(' '), 'INVALID_VECTOR')
  }

  const config = {
    ...DEFAULT_NORMALIZATION,
    ...options,
    centerIndices: options.centerIndices ?? DEFAULT_NORMALIZATION.centerIndices,
    shoulderIndices: options.shoulderIndices ?? DEFAULT_NORMALIZATION.shoulderIndices,
    hipIndices: options.hipIndices ?? DEFAULT_NORMALIZATION.hipIndices
  }
  const epsilon = Number.isFinite(config.epsilon) && config.epsilon > 0
    ? config.epsilon
    : DEFAULT_NORMALIZATION.epsilon

  const center = midpoint(vector, config.centerIndices)
  const centered = new Array(POSE_VECTOR_LENGTH)
  for (let index = 0; index < POSE_LANDMARK_COUNT; index += 1) {
    const offset = index * 3
    centered[offset] = vector[offset] - center[0]
    centered[offset + 1] = vector[offset + 1] - center[1]
    centered[offset + 2] = vector[offset + 2] - center[2]
  }

  const { scale, source } = resolveScale(vector, { ...config, epsilon })

  if (scale === 0) {
    return {
      vector: centered,
      normalized: false,
      scale: 0,
      center,
      scaleSource: source,
      epsilon,
      preprocessingVersion: PREPROCESSING_VERSION
    }
  }

  return {
    vector: centered.map((value) => value / scale),
    normalized: true,
    scale,
    center,
    scaleSource: source,
    epsilon,
    preprocessingVersion: PREPROCESSING_VERSION
  }
}
