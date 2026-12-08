// Preparación de dataset para una futura fase de entrenamiento MLP/LSTM.
//
// Esta fase NO guarda nada de forma automática ni envía datos a PostgreSQL o
// MongoDB. Las muestras viven en memoria durante la sesión y solo se
// serializan cuando el usuario pulsa explícitamente "Exportar dataset JSON".
// Tampoco se graba vídeo ni se generan etiquetas humanas: `labels.technique`
// permanece en null y `labels.source` indica "none".

import { LANDMARK_NAMES, POSE_LANDMARK_COUNT } from './poseMath'
import {
  PREPROCESSING_VERSION,
  extractPoseVector,
  extractVisibilityVector,
  normalizePoseVector,
  validatePoseVector
} from './poseVector'
import {
  UPPER_BODY_LABELS,
  UPPER_BODY_LANDMARK_INDICES,
  UPPER_BODY_VECTOR_LENGTH,
  extractUpperBodyVector,
  extractUpperBodyVisibility
} from './upperBodyPose'

export const DATASET_VERSION = 'smartfit-pose-dataset/3a.1'
export const DEFAULT_MAX_FRAMES = 1800 // ~1 minuto a 30 FPS; evita crecer sin límite

const round = (value, decimals = 6) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return null
  const factor = 10 ** decimals
  return Math.round(value * factor) / factor
}

const roundVector = (vector, decimals = 6) => vector.map((value) => round(value, decimals))

const sessionIdFor = (timestamp) => {
  const random = Math.random().toString(36).slice(2, 8)
  return `pose-${timestamp}-${random}`
}

/**
 * Construye una muestra serializable a partir de un frame ya validado.
 * Lanza PoseVectorError si los landmarks no permiten un vector de 99 valores.
 */
export function createFrameRecord({
  frameIndex,
  timeMs,
  landmarks,
  angles = {},
  detection = {},
  counter = {},
  normalization = {},
  mirrored = true
}) {
  const vector = extractPoseVector(landmarks)
  const normalized = normalizePoseVector(vector, normalization)
  const visibility = extractVisibilityVector(landmarks)

  return {
    frame_index: frameIndex,
    time_ms: Math.round(timeMs),
    time_s: round(timeMs / 1000, 3),
    landmark_count: POSE_LANDMARK_COUNT,
    landmarks: landmarks.map((point, index) => ({
      index,
      name: LANDMARK_NAMES[index],
      x: round(point.x),
      y: round(point.y),
      z: round(point.z),
      visibility: round(point.visibility, 4)
    })),
    vector: roundVector(vector),
    normalized_vector: roundVector(normalized.vector),
    normalization: {
      applied: normalized.normalized,
      scale_source: normalized.scaleSource,
      scale: round(normalized.scale),
      center: normalized.center.map((value) => round(value)),
      preprocessing_version: PREPROCESSING_VERSION
    },
    visibility,
    angles: {
      left_knee: round(angles.leftKnee, 2),
      right_knee: round(angles.rightKnee, 2),
      left_hip: round(angles.leftHip, 2),
      right_hip: round(angles.rightHip, 2),
      left_elbow: round(angles.leftElbow, 2),
      right_elbow: round(angles.rightElbow, 2)
    },
    detection: {
      detected: Boolean(detection.detected),
      low_visibility: Boolean(detection.lowVisibility),
      visibility: round(detection.visibility, 4)
    },
    counter: {
      state: counter.state ?? null,
      reps: Number.isFinite(counter.reps) ? counter.reps : 0,
      average_knee: round(counter.averageKnee, 2)
    },
    mirrored: Boolean(mirrored),
    labels: {
      // Sin anotación humana: no se inventa "correcta" ni "incorrecta".
      technique: null,
      source: 'none'
    }
  }
}

/**
 * Muestra del modo diagnóstico de tren superior.
 *
 * - `upper_body.vector` contiene 21 valores (7 landmarks × 3) y nunca rellena
 *   huecos.
 * - `vector`/`normalized_vector` de 99 valores solo se incluyen si MediaPipe
 *   entregó los 33 landmarks con coordenadas finitas. Si faltan, quedan en
 *   null; no se rellenan con ceros.
 * - Las piernas pueden existir como predicción de MediaPipe aunque no estén en
 *   el encuadre. Por eso se conserva `visibility` completa cuando está
 *   disponible, para no confundir una predicción con una medición fiable.
 */
export function createUpperBodyFrameRecord({
  frameIndex,
  timeMs,
  landmarks,
  angles = {},
  detection = {},
  mirrored = true,
  includeFullPose = true
}) {
  const upperBodyVector = extractUpperBodyVector(landmarks)
  const upperVisibility = extractUpperBodyVisibility(landmarks)

  let fullVector = null
  let normalizedFullVector = null
  let fullVisibility = null
  let normalizationInfo = {
    applied: false,
    reason: 'full_body_landmarks_unavailable',
    preprocessing_version: PREPROCESSING_VERSION
  }

  if (includeFullPose) {
    try {
      fullVector = extractPoseVector(landmarks)
      const normalized = normalizePoseVector(fullVector)
      normalizedFullVector = roundVector(normalized.vector)
      fullVisibility = extractVisibilityVector(landmarks)
      normalizationInfo = {
        applied: normalized.normalized,
        scale_source: normalized.scaleSource,
        scale: round(normalized.scale),
        center: normalized.center.map((value) => round(value)),
        preprocessing_version: PREPROCESSING_VERSION
      }
    } catch {
      // Las coordenadas de las piernas no son válidas: se conserva solo el
      // vector superior. No se inventan valores para completar 99 posiciones.
      fullVector = null
      normalizedFullVector = null
      fullVisibility = null
    }
  }

  return {
    mode: 'upper_body',
    frame_index: frameIndex,
    time_ms: Math.round(timeMs),
    time_s: round(timeMs / 1000, 3),
    landmark_count: POSE_LANDMARK_COUNT,
    landmarks: landmarks.map((point, index) => ({
      index,
      name: LANDMARK_NAMES[index],
      x: round(point?.x),
      y: round(point?.y),
      z: round(point?.z),
      visibility: round(point?.visibility, 4)
    })),
    upper_body: {
      landmark_indices: [...UPPER_BODY_LANDMARK_INDICES],
      landmark_names: UPPER_BODY_LANDMARK_INDICES.map((index) => UPPER_BODY_LABELS[index]),
      vector_length: UPPER_BODY_VECTOR_LENGTH,
      vector: roundVector(upperBodyVector),
      visibility: upperVisibility.map((value) => round(value, 4))
    },
    vector: fullVector ? roundVector(fullVector) : null,
    normalized_vector: normalizedFullVector,
    normalization: normalizationInfo,
    visibility: fullVisibility,
    angles: {
      left_elbow: round(angles.leftElbow, 2),
      right_elbow: round(angles.rightElbow, 2)
    },
    detection: {
      detected: Boolean(detection.detected),
      low_visibility: Boolean(detection.lowVisibility),
      angles_ready: Boolean(detection.anglesReady),
      visibility: round(detection.visibility, 4),
      visible_count: Number.isFinite(detection.visibleCount) ? detection.visibleCount : null,
      missing_required: Array.isArray(detection.missingRequired) ? detection.missingRequired : []
    },
    mirrored: Boolean(mirrored),
    labels: {
      technique: null,
      source: 'none'
    }
  }
}

/**
 * Contenedor en memoria. `now` es inyectable para pruebas deterministas.
 */
export function createPoseSession({
  exercise = 'sentadilla',
  mode = 'real',
  now = () => Date.now(),
  maxFrames = DEFAULT_MAX_FRAMES
} = {}) {
  const startedAt = now()
  const sessionId = sessionIdFor(startedAt)
  const frames = []
  let droppedFrames = 0

  return {
    sessionId,
    startedAt,
    exercise,
    mode,
    maxFrames,
    get frames() { return frames },
    get size() { return frames.length },
    get droppedFrames() { return droppedFrames },
    get isFull() { return frames.length >= maxFrames },
    addFrame(record) {
      if (frames.length >= maxFrames) {
        droppedFrames += 1
        return { added: false, reason: 'max-frames' }
      }
      frames.push(record)
      return { added: true, reason: null }
    },
    clear() {
      frames.length = 0
      droppedFrames = 0
    },
    toJSON(meta = {}) {
      return {
        dataset_version: DATASET_VERSION,
        preprocessing_version: PREPROCESSING_VERSION,
        session_id: sessionId,
        started_at: new Date(startedAt).toISOString(),
        exercise,
        mode,
        frame_count: frames.length,
        dropped_frames: droppedFrames,
        exported_at: new Date(now()).toISOString(),
        labels_policy: 'Sin etiquetas humanas. technique=null y source="none" en todas las muestras.',
        notes: meta.notes ?? 'Muestras experimentales de MediaPipe Pose Landmarker. No usar como verdad clínica.',
        frames
      }
    }
  }
}

/**
 * Descarga explícita del dataset. Solo debe llamarse desde una acción del
 * usuario (botón). No hay guardado automático ni petición de red.
 */
export function downloadDatasetJSON(dataset, filename = 'smartfit-pose-dataset.json') {
  if (typeof document === 'undefined' || typeof URL === 'undefined') {
    throw new Error('La exportación solo está disponible en el navegador.')
  }
  const payload = typeof dataset === 'string' ? dataset : JSON.stringify(dataset, null, 2)
  const blob = new Blob([payload], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
  return { filename, bytes: blob.size }
}

/**
 * Utilidad para consumidores externos que ya tienen un vector: comprueba que
 * el vector normalizado mantiene el contrato de 99 valores.
 */
export function assertDatasetVector(vector) {
  const result = validatePoseVector(vector)
  if (!result.valid) throw new Error(result.errors.join(' '))
  return true
}
