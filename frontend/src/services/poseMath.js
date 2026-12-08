// Geometría de pose compartida por el análisis continuo y las pruebas.
// Todos los cálculos usan los landmarks normalizados de imagen de MediaPipe
// (x, y en [0, 1] y z relativo). No se mezclan con worldLandmarks.

export const POSE_LANDMARK_COUNT = 33

// Orden oficial de MediaPipe Pose (BlazePose). No reordenar: la vectorización
// de 99 valores depende de este índice.
export const LANDMARK_NAMES = Object.freeze([
  'nose',
  'left_eye_inner',
  'left_eye',
  'left_eye_outer',
  'right_eye_inner',
  'right_eye',
  'right_eye_outer',
  'left_ear',
  'right_ear',
  'mouth_left',
  'mouth_right',
  'left_shoulder',
  'right_shoulder',
  'left_elbow',
  'right_elbow',
  'left_wrist',
  'right_wrist',
  'left_pinky',
  'right_pinky',
  'left_index',
  'right_index',
  'left_thumb',
  'right_thumb',
  'left_hip',
  'right_hip',
  'left_knee',
  'right_knee',
  'left_ankle',
  'right_ankle',
  'left_heel',
  'right_heel',
  'left_foot_index',
  'right_foot_index'
])

export const LANDMARK = Object.freeze({
  NOSE: 0,
  LEFT_SHOULDER: 11,
  RIGHT_SHOULDER: 12,
  LEFT_ELBOW: 13,
  RIGHT_ELBOW: 14,
  LEFT_WRIST: 15,
  RIGHT_WRIST: 16,
  LEFT_HIP: 23,
  RIGHT_HIP: 24,
  LEFT_KNEE: 25,
  RIGHT_KNEE: 26,
  LEFT_ANKLE: 27,
  RIGHT_ANKLE: 28,
  LEFT_HEEL: 29,
  RIGHT_HEEL: 30,
  LEFT_FOOT_INDEX: 31,
  RIGHT_FOOT_INDEX: 32
})

// Conexiones usadas para dibujar el esqueleto. Se limitan a tronco, brazos y
// piernas; la cara se omite porque no aporta información al conteo de sentadilla.
export const POSE_CONNECTIONS = Object.freeze([
  [11, 12],
  [11, 13], [13, 15],
  [12, 14], [14, 16],
  [11, 23], [12, 24], [23, 24],
  [23, 25], [25, 27], [27, 29], [29, 31],
  [24, 26], [26, 28], [28, 30], [30, 32],
  [15, 17], [15, 19], [15, 21],
  [16, 18], [16, 20], [16, 22]
])

// Articulaciones que deben verse con claridad para considerar que la persona
// está dentro del encuadre y el conteo es fiable.
export const KEY_LANDMARKS = Object.freeze([11, 12, 23, 24, 25, 26, 27, 28])

export const isFiniteNumber = (value) => typeof value === 'number' && Number.isFinite(value)

export function isValidLandmark(point) {
  return Boolean(point) &&
    isFiniteNumber(point.x) &&
    isFiniteNumber(point.y) &&
    isFiniteNumber(point.z)
}

const vectorBetween = (from, to, useZ, aspectRatio) => (
  useZ
    ? [(from.x - to.x) * aspectRatio, from.y - to.y, from.z - to.z]
    : [(from.x - to.x) * aspectRatio, from.y - to.y]
)

const norm = (values) => Math.hypot(...values)

/**
 * Ángulo geométrico en el vértice `b` formado por los segmentos b→a y b→c.
 * Devuelve grados sin redondear, o null si falta algún punto o el segmento
 * tiene longitud cero. Es preferible null a un ángulo inventado.
 */
export function angleDegrees(a, b, c, { useZ = false, aspectRatio = 1 } = {}) {
  if (!isValidLandmark(a) || !isValidLandmark(b) || !isValidLandmark(c)) return null

  const ba = vectorBetween(a, b, useZ, aspectRatio)
  const bc = vectorBetween(c, b, useZ, aspectRatio)
  const magnitude = norm(ba) * norm(bc)
  if (!Number.isFinite(magnitude) || magnitude < 1e-9) return null

  const dot = ba.reduce((sum, value, index) => sum + value * bc[index], 0)
  const cosine = Math.max(-1, Math.min(1, dot / magnitude))
  return (Math.acos(cosine) * 180) / Math.PI
}

/**
 * Ángulos articulares usados por la interfaz y por la máquina de estados.
 * `leftKnee` y `rightKnee` son los únicos obligatorios para contar sentadillas;
 * el resto se ofrece como contexto experimental.
 */
export function jointAngles(landmarks, options) {
  if (!Array.isArray(landmarks) || landmarks.length !== POSE_LANDMARK_COUNT) {
    return { leftKnee: null, rightKnee: null, leftHip: null, rightHip: null, leftElbow: null, rightElbow: null }
  }

  return {
    leftKnee: angleDegrees(landmarks[23], landmarks[25], landmarks[27], options),
    rightKnee: angleDegrees(landmarks[24], landmarks[26], landmarks[28], options),
    leftHip: angleDegrees(landmarks[11], landmarks[23], landmarks[25], options),
    rightHip: angleDegrees(landmarks[12], landmarks[24], landmarks[26], options),
    leftElbow: angleDegrees(landmarks[11], landmarks[13], landmarks[15], options),
    rightElbow: angleDegrees(landmarks[12], landmarks[14], landmarks[16], options)
  }
}

export function averageKneeAngle(leftKnee, rightKnee) {
  const values = [leftKnee, rightKnee].filter(isFiniteNumber)
  if (!values.length) return null
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

export function kneeAsymmetry(leftKnee, rightKnee) {
  if (!isFiniteNumber(leftKnee) || !isFiniteNumber(rightKnee)) return null
  return Math.abs(leftKnee - rightKnee)
}

export function averageVisibility(landmarks, indices = KEY_LANDMARKS) {
  if (!Array.isArray(landmarks) || !landmarks.length) return 0
  const values = indices
    .map((index) => landmarks[index]?.visibility)
    .filter(isFiniteNumber)
  if (!values.length) return 0
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

/**
 * Estado de detección legible por la interfaz. `missing` enumera los
 * landmarks clave que no alcanzan el umbral de visibilidad.
 */
export function assessPose(landmarks, { visibilityThreshold = 0.5 } = {}) {
  if (!Array.isArray(landmarks) || landmarks.length !== POSE_LANDMARK_COUNT) {
    return {
      detected: false,
      lowVisibility: false,
      enoughVisible: false,
      visibility: 0,
      missing: [],
      message: 'Sin persona detectada en el encuadre.'
    }
  }

  const missing = KEY_LANDMARKS.filter((index) => {
    const point = landmarks[index]
    return !isValidLandmark(point) || !isFiniteNumber(point.visibility) || point.visibility < visibilityThreshold
  })
  const visibility = averageVisibility(landmarks)
  const lowVisibility = visibility < visibilityThreshold || missing.length > 0
  const enoughVisible = missing.length === 0

  return {
    detected: true,
    lowVisibility,
    enoughVisible,
    visibility,
    missing,
    message: lowVisibility
      ? 'Visibilidad insuficiente: coloca el cuerpo completo dentro del encuadre y mejora la iluminación.'
      : 'Pose detectada con visibilidad suficiente.'
  }
}
