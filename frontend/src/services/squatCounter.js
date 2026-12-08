// Conteo experimental de sentadillas mediante máquina de estados.
//
// Importante: contar una repetición NO equivale a validar la técnica. Este
// módulo solo mide una transición geométrica de los ángulos de rodilla. La
// asimetría se expone aparte y la futura clasificación MLP/LSTM no está
// implementada ni entrenada en esta fase.

import { averageKneeAngle, isFiniteNumber, kneeAsymmetry } from './poseMath'

export const SQUAT_STATES = Object.freeze({
  NO_DETECTION: 'sin_deteccion',
  READY: 'preparado',
  DESCENDING: 'descenso',
  BOTTOM: 'posicion_inferior',
  ASCENDING: 'ascenso',
  COMPLETED: 'repeticion_completada'
})

export const SQUAT_STATE_LABELS = Object.freeze({
  [SQUAT_STATES.NO_DETECTION]: 'Sin detección',
  [SQUAT_STATES.READY]: 'Preparado',
  [SQUAT_STATES.DESCENDING]: 'Descenso',
  [SQUAT_STATES.BOTTOM]: 'Posición inferior',
  [SQUAT_STATES.ASCENDING]: 'Ascenso',
  [SQUAT_STATES.COMPLETED]: 'Repetición completada'
})

// Umbrales en grados de rodilla. Son criterios experimentales, no valores
// clínicos ni validados con un dataset humano. La separación entre umbrales
// (histéresis) evita que el ruido del landmark genere repeticiones dobles.
export const DEFAULT_SQUAT_CONFIG = Object.freeze({
  standingAngle: 160,      // de pie / extensión casi completa
  descendingAngle: 145,    // inicio del descenso
  bottomAngle: 100,        // flexión profunda
  ascendingAngle: 120,     // abandona la posición inferior
  minRepDurationMs: 300,   // evita rebotes muy rápidos
  maxRepDurationMs: 10000, // descarta transiciones anormalmente lentas
  lostFrameToleranceMs: 400, // pérdida breve de detección sin reiniciar fase
  smoothingAlpha: 0.5      // EMA: 1 = sin suavizado, 0 = congelado
})

function normalizeConfig(options) {
  const config = { ...DEFAULT_SQUAT_CONFIG, ...options }
  const numericKeys = [
    'standingAngle',
    'descendingAngle',
    'bottomAngle',
    'ascendingAngle',
    'minRepDurationMs',
    'maxRepDurationMs',
    'lostFrameToleranceMs'
  ]
  numericKeys.forEach((key) => {
    if (!isFiniteNumber(config[key])) config[key] = DEFAULT_SQUAT_CONFIG[key]
  })
  if (!isFiniteNumber(config.smoothingAlpha) || config.smoothingAlpha <= 0 || config.smoothingAlpha > 1) {
    config.smoothingAlpha = DEFAULT_SQUAT_CONFIG.smoothingAlpha
  }
  return config
}

export function evaluateAsymmetry(leftKnee, rightKnee, threshold = 12) {
  const asymmetry = kneeAsymmetry(leftKnee, rightKnee)
  if (asymmetry == null) {
    return { available: false, asymmetry: null, threshold, flagged: false }
  }
  return {
    available: true,
    asymmetry,
    threshold,
    flagged: asymmetry > threshold
  }
}

export function createSquatCounter(options = {}) {
  const config = normalizeConfig(options)

  let state = SQUAT_STATES.NO_DETECTION
  let reps = 0
  let smoothedKnee = null
  let descentStartedAt = null
  let lastDetectionAt = null
  let lastRepAt = null
  let armed = false

  const snapshot = (extra = {}) => ({
    state,
    stateLabel: SQUAT_STATE_LABELS[state],
    reps,
    smoothedKnee: smoothedKnee == null ? null : Number(smoothedKnee.toFixed(1)),
    lastRepAt,
    ...extra
  })

  function reset({ keepReps = false } = {}) {
    state = SQUAT_STATES.NO_DETECTION
    if (!keepReps) reps = 0
    smoothedKnee = null
    descentStartedAt = null
    lastDetectionAt = null
    lastRepAt = null
    armed = false
    return snapshot()
  }

  /**
   * Procesa una observación. `detected` debe ser false cuando MediaPipe no
   * devuelve pose o cuando faltan los ángulos de rodilla.
   */
  function update({ leftKnee, rightKnee, detected = true, timestamp } = {}) {
    const now = isFiniteNumber(timestamp) ? timestamp : Date.now()
    const average = averageKneeAngle(leftKnee, rightKnee)
    const hasPose = detected !== false && average != null

    if (!hasPose) {
      // Una pérdida breve no debe reiniciar la fase: la persona puede haber
      // salido un instante del encuadre. Tras el margen, se reinicia la fase
      // pero se conservan las repeticiones ya contadas.
      const lostSince = lastDetectionAt == null ? now : lastDetectionAt
      if (lastDetectionAt == null || now - lostSince > config.lostFrameToleranceMs) {
        state = SQUAT_STATES.NO_DETECTION
        smoothedKnee = null
        descentStartedAt = null
        lastDetectionAt = null
        armed = false
      }
      return snapshot({ averageKnee: average, detected: false })
    }

    lastDetectionAt = now
    smoothedKnee = smoothedKnee == null
      ? average
      : config.smoothingAlpha * average + (1 - config.smoothingAlpha) * smoothedKnee

    if (state === SQUAT_STATES.NO_DETECTION) {
      state = SQUAT_STATES.READY
    }

    let counted = false

    switch (state) {
      case SQUAT_STATES.READY:
        if (smoothedKnee >= config.standingAngle) {
          // Solo se permite iniciar un descenso tras observar una extensión
          // suficiente. Evita contar una repetición al reentrar en el
          // encuadre con la persona ya agachada.
          armed = true
        } else if (armed && smoothedKnee <= config.descendingAngle) {
          state = SQUAT_STATES.DESCENDING
          descentStartedAt = now
        }
        break
      case SQUAT_STATES.DESCENDING:
        if (smoothedKnee <= config.bottomAngle) {
          state = SQUAT_STATES.BOTTOM
        } else if (smoothedKnee >= config.standingAngle) {
          // Se recuperó la posición de pie sin llegar abajo: no cuenta.
          state = SQUAT_STATES.READY
          descentStartedAt = null
        }
        break
      case SQUAT_STATES.BOTTOM:
        if (smoothedKnee >= config.ascendingAngle) {
          state = SQUAT_STATES.ASCENDING
        }
        break
      case SQUAT_STATES.ASCENDING:
        if (smoothedKnee <= config.bottomAngle) {
          // Oscilación: vuelve a la posición inferior sin duplicar el conteo.
          state = SQUAT_STATES.BOTTOM
        } else if (smoothedKnee >= config.standingAngle) {
          const duration = now - (descentStartedAt ?? now)
          if (duration >= config.minRepDurationMs && duration <= config.maxRepDurationMs) {
            reps += 1
            lastRepAt = now
            counted = true
          }
          state = SQUAT_STATES.COMPLETED
        }
        break
      case SQUAT_STATES.COMPLETED:
        // La repetición completada vuelve a "preparado" en la siguiente
        // observación, obligando a un nuevo descenso antes de contar otra.
        state = SQUAT_STATES.READY
        armed = smoothedKnee >= config.standingAngle
        break
      default:
        state = SQUAT_STATES.READY
    }

    // `COMPLETED` es un estado efímero: se muestra una vez y en la siguiente
    // actualización pasa a READY. `counted` permite a un consumidor detectar
    // exactamente el frame en el que se incrementó el contador.
    return snapshot({
      averageKnee: average,
      detected: true,
      counted,
      durationMs: descentStartedAt == null ? null : now - descentStartedAt
    })
  }

  return {
    config,
    update,
    reset,
    snapshot: () => snapshot(),
    get state() { return state },
    get reps() { return reps }
  }
}
