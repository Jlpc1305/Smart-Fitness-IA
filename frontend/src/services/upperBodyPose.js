// Modo diagnóstico de tren superior.
//
// Reutiliza los landmarks normalizados de imagen de MediaPipe. No completa
// piernas ni rellena puntos ausentes: si una articulación no es visible, el
// ángulo correspondiente es null.
//
// Vector propio del tren superior: 7 landmarks × 3 coordenadas = 21 valores en
// este orden fijo:
//   0 nariz, 11 hombro izq., 12 hombro der., 13 codo izq.,
//   14 codo der., 15 muñeca izq., 16 muñeca der.
//
// Las caderas (23, 24) solo se dibujan de forma opcional cuando son visibles y
// NO forman parte del vector de 21 valores.

import { POSE_LANDMARK_COUNT, angleDegrees, isFiniteNumber, isValidLandmark } from './poseMath'
import { PoseVectorError } from './poseVector'

export const UPPER_BODY_VECTOR_LENGTH = 21
export const UPPER_BODY_LANDMARK_INDICES = Object.freeze([0, 11, 12, 13, 14, 15, 16])
export const UPPER_BODY_ANGLE_INDICES = Object.freeze([11, 13, 15, 12, 14, 16])
export const UPPER_BODY_REQUIRED_INDICES = Object.freeze([11, 12, 13, 14, 15, 16])
export const UPPER_BODY_OPTIONAL_INDICES = Object.freeze([23, 24])
export const UPPER_BODY_DRAW_INDICES = Object.freeze([0, 11, 12, 13, 14, 15, 16, 23, 24])

export const UPPER_BODY_LABELS = Object.freeze({
  0: 'Nariz',
  11: 'Hombro izq.',
  12: 'Hombro der.',
  13: 'Codo izq.',
  14: 'Codo der.',
  15: 'Muñeca izq.',
  16: 'Muñeca der.',
  23: 'Cadera izq.',
  24: 'Cadera der.'
})

export const UPPER_BODY_SHORT_LABELS = Object.freeze({
  0: 'Nariz',
  11: 'H. izq.',
  12: 'H. der.',
  13: 'Codo izq.',
  14: 'Codo der.',
  15: 'Muñ. izq.',
  16: 'Muñ. der.',
  23: 'Cad. izq.',
  24: 'Cad. der.'
})

// Conexiones visibles del diagnóstico. Las caderas solo aparecen si superan el
// umbral de visibilidad; el dibujo lo comprueba en cada frame.
export const UPPER_BODY_CONNECTIONS = Object.freeze([
  [11, 12],
  [11, 13], [13, 15],
  [12, 14], [14, 16],
  [11, 23], [12, 24], [23, 24]
])

const pointIsVisible = (landmarks, index, threshold) => {
  const point = landmarks?.[index]
  return isValidLandmark(point) && isFiniteNumber(point.visibility) && point.visibility >= threshold
}

/**
 * Ángulos de codo con los landmarks hombro → codo → muñeca.
 * Devuelve null si falta alguno de los tres puntos o su visibilidad es
 * insuficiente. No usa las piernas ni exige que estén en el encuadre.
 */
export function upperBodyAngles(landmarks, { visibilityThreshold = 0.5 } = {}) {
  if (!Array.isArray(landmarks) || landmarks.length !== POSE_LANDMARK_COUNT) {
    return { leftElbow: null, rightElbow: null }
  }

  const leftVisible = [11, 13, 15].every((index) => pointIsVisible(landmarks, index, visibilityThreshold))
  const rightVisible = [12, 14, 16].every((index) => pointIsVisible(landmarks, index, visibilityThreshold))

  return {
    leftElbow: leftVisible ? angleDegrees(landmarks[11], landmarks[13], landmarks[15]) : null,
    rightElbow: rightVisible ? angleDegrees(landmarks[12], landmarks[14], landmarks[16]) : null
  }
}

/**
 * Vector independiente de 21 valores. Lanza PoseVectorError si falta un punto
 * o contiene NaN/Infinity; nunca rellena huecos con ceros.
 */
export function extractUpperBodyVector(landmarks) {
  if (!Array.isArray(landmarks) || landmarks.length !== POSE_LANDMARK_COUNT) {
    throw new PoseVectorError(
      `El modo diagnóstico necesita ${POSE_LANDMARK_COUNT} landmarks de MediaPipe.`,
      'WRONG_LANDMARK_COUNT'
    )
  }

  const vector = new Array(UPPER_BODY_VECTOR_LENGTH)
  UPPER_BODY_LANDMARK_INDICES.forEach((landmarkIndex, position) => {
    const point = landmarks[landmarkIndex]
    if (!isValidLandmark(point)) {
      throw new PoseVectorError(
        `Falta un punto visible del tren superior (índice ${landmarkIndex}, ${UPPER_BODY_LABELS[landmarkIndex]}).`,
        'MISSING_UPPER_BODY_LANDMARK'
      )
    }
    vector[position * 3] = point.x
    vector[position * 3 + 1] = point.y
    vector[position * 3 + 2] = point.z
  })

  return vector
}

export function extractUpperBodyVisibility(landmarks) {
  if (!Array.isArray(landmarks) || landmarks.length !== POSE_LANDMARK_COUNT) {
    throw new PoseVectorError(
      `El modo diagnóstico necesita ${POSE_LANDMARK_COUNT} landmarks para extraer visibilidades.`,
      'WRONG_LANDMARK_COUNT'
    )
  }

  return UPPER_BODY_LANDMARK_INDICES.map((landmarkIndex) => {
    const point = landmarks[landmarkIndex]
    if (!isValidLandmark(point) || !isFiniteNumber(point.visibility)) {
      throw new PoseVectorError(
        `El punto ${UPPER_BODY_LABELS[landmarkIndex]} no tiene visibilidad numérica.`,
        'INVALID_UPPER_BODY_VISIBILITY'
      )
    }
    return Math.max(0, Math.min(1, point.visibility))
  })
}

/**
 * Estado del tren superior. Requiere hombros, codos y muñecas para calcular
 * ángulos; la nariz se informa aparte y las caderas son opcionales.
 */
export function assessUpperBody(landmarks, { visibilityThreshold = 0.5 } = {}) {
  if (!Array.isArray(landmarks) || landmarks.length !== POSE_LANDMARK_COUNT) {
    return {
      detected: false,
      lowVisibility: false,
      enoughVisible: false,
      anglesReady: false,
      visibility: 0,
      visibleCount: 0,
      visibleIndices: [],
      missingRequired: [...UPPER_BODY_REQUIRED_INDICES],
      missingOptional: [...UPPER_BODY_OPTIONAL_INDICES],
      message: 'Sin persona detectada para el diagnóstico de tren superior.'
    }
  }

  const missingRequired = UPPER_BODY_REQUIRED_INDICES.filter(
    (index) => !pointIsVisible(landmarks, index, visibilityThreshold)
  )
  const missingOptional = UPPER_BODY_OPTIONAL_INDICES.filter(
    (index) => !pointIsVisible(landmarks, index, visibilityThreshold)
  )
  const visibleIndices = UPPER_BODY_DRAW_INDICES.filter(
    (index) => pointIsVisible(landmarks, index, visibilityThreshold)
  )
  const requiredVisibility = UPPER_BODY_REQUIRED_INDICES
    .map((index) => landmarks[index]?.visibility)
    .filter(isFiniteNumber)
  const visibility = requiredVisibility.length
    ? requiredVisibility.reduce((sum, value) => sum + value, 0) / requiredVisibility.length
    : 0

  const angles = upperBodyAngles(landmarks, { visibilityThreshold })
  const anglesReady = angles.leftElbow != null && angles.rightElbow != null
  const lowVisibility = missingRequired.length > 0

  const missingNames = missingRequired.map((index) => UPPER_BODY_LABELS[index]).join(', ')
  return {
    detected: true,
    lowVisibility,
    enoughVisible: !lowVisibility,
    anglesReady,
    visibility,
    visibleCount: visibleIndices.length,
    visibleIndices,
    missingRequired,
    missingOptional,
    message: lowVisibility
      ? `Tren superior incompleto: faltan ${missingNames}. Mantén hombros, codos y muñecas dentro del encuadre.`
      : ''
  }
}
