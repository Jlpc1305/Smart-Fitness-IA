// MediaPipe Pose Landmarker en modo VIDEO (inferencia continúa desde la página).
// Se mantiene un único landmarker por pestaña para no recargar el modelo en
// cada frame. El fallback GPU → CPU conserva el comportamiento de la fase 2.
//
// Los WASM y el modelo .task se sirven localmente desde public/mediapipe. No se
// usa ningún CDN: la versión instalada y los recursos copiados deben coincidir.

export const MEDIAPIPE_VERSION = '0.10.35'
const APP_BASE = import.meta.env?.BASE_URL || '/'
const LOCAL_MEDIAPIPE_ROOT = `${APP_BASE.replace(/\/$/, '')}/mediapipe`
export const POSE_WASM_ROOT = `${LOCAL_MEDIAPIPE_ROOT}/wasm`
export const POSE_MODEL_FILE = 'pose_landmarker_lite.task'
export const POSE_MODEL_URL = `${LOCAL_MEDIAPIPE_ROOT}/models/${POSE_MODEL_FILE}`

let landmarker = null
let delegate = null
let initPromise = null
let lastTimestamp = 0

/**
 * Error con causa explícita para que la interfaz pueda distinguir entre WASM
 * ausente, modelo .task inaccesible, fallo de inicialización y fallo de
 * inferencia. El mensaje conserva siempre el detalle original.
 */
export class MediaPipeSetupError extends Error {
  constructor(message, code, { cause } = {}) {
    super(message)
    this.name = 'MediaPipeSetupError'
    this.code = code
    if (cause) this.cause = cause
  }
}

const errorDetail = (error) => (
  error instanceof Error ? error.message : String(error || 'error desconocido')
)

const wasmUnavailable = (cause) => new MediaPipeSetupError(
  `Archivos WASM no disponibles en ${POSE_WASM_ROOT}. Comprueba que public/mediapipe/wasm exista y que Vite los sirva con HTTP 200. Detalle: ${errorDetail(cause)}`,
  'WASM_UNAVAILABLE',
  { cause }
)

const modelUnavailable = (cause, modelUrl) => new MediaPipeSetupError(
  `Modelo .task no disponible en ${modelUrl}. Comprueba que public/mediapipe/models/${modelUrl.split('/').at(-1)} exista y que Vite lo sirva con HTTP 200. Detalle: ${errorDetail(cause)}`,
  'MODEL_UNAVAILABLE',
  { cause }
)

const initFailed = (cause) => new MediaPipeSetupError(
  `Error al inicializar MediaPipe (${MEDIAPIPE_VERSION}): ${errorDetail(cause)}`,
  'INIT_FAILED',
  { cause }
)

const inferenceFailed = (cause) => new MediaPipeSetupError(
  `Error de inferencia de MediaPipe: ${errorDetail(cause)}`,
  'INFERENCE_ERROR',
  { cause }
)

/**
 * Crea el landmarker. El modelo .task se carga desde la misma base local que
 * los WASM, así que no hay peticiones remotas ni errores CORS asociados.
 */
async function buildLandmarker(PoseLandmarker, vision, selectedDelegate, modelUrl) {
  return PoseLandmarker.createFromOptions(vision, {
    baseOptions: {
      modelAssetPath: modelUrl,
      delegate: selectedDelegate
    },
    runningMode: 'VIDEO',
    numPoses: 1,
    minPoseDetectionConfidence: 0.5,
    minPosePresenceConfidence: 0.5,
    minTrackingConfidence: 0.5
  })
}

/**
 * Inicializa el landmarker una sola vez. Si la inicialización falla, se
 * libera la promesa para permitir un nuevo intento (por ejemplo, al volver a
 * activar la cámara).
 */
export async function getPoseLandmarker({ full = false } = {}) {
  const modelUrl = full ? POSE_MODEL_URL.replace('_lite.task', '_full.task') : POSE_MODEL_URL
  if (landmarker) return landmarker
  if (initPromise) return initPromise

  const pending = (async () => {
    let FilesetResolver
    let PoseLandmarker
    let vision
    try {
      ({ FilesetResolver, PoseLandmarker } = await import('@mediapipe/tasks-vision'))
      vision = await FilesetResolver.forVisionTasks(POSE_WASM_ROOT)
    } catch (error) {
      throw wasmUnavailable(error)
    }

    let detector
    let selectedDelegate = 'GPU'
    try {
      detector = await buildLandmarker(PoseLandmarker, vision, 'GPU', modelUrl)
    } catch (gpuError) {
      try {
        detector = await buildLandmarker(PoseLandmarker, vision, 'CPU', modelUrl)
        selectedDelegate = 'CPU'
      } catch (cpuError) {
        const detail = `GPU: ${errorDetail(gpuError)} · CPU: ${errorDetail(cpuError)}`
        // Si el fallo de ambos delegates menciona el modelo o la red, se
        // informa como modelo no disponible; si no, como inicialización.
        if (/model|\.task|fetch|http|network/i.test(detail)) {
          throw modelUnavailable(new Error(detail), modelUrl)
        }
        throw initFailed(new Error(detail))
      }
    }
    if (initPromise !== pending) {
      detector.close()
      return null
    }
    landmarker = detector
    delegate = selectedDelegate
    lastTimestamp = 0
    return detector
  })()
  initPromise = pending

  try {
    return await pending
  } finally {
    if (initPromise === pending) initPromise = null
  }
}

export function getLandmarkerDelegate() {
  return delegate
}

/**
 * Infiere sobre el frame actual del video. Devuelve únicamente la primera
 * persona (numPoses = 1) o null si no hay pose. El timestamp debe ser
 * monótono: MediaPipe lanza un error si se repite o retrocede.
 */
export function detectLandmarks(detector, video, timestampMs) {
  if (!detector) {
    throw new MediaPipeSetupError(
      'Error de inferencia de MediaPipe: el detector de pose no está inicializado.',
      'INFERENCE_ERROR'
    )
  }
  if (!video) {
    throw new MediaPipeSetupError(
      'Error de inferencia de MediaPipe: no hay video de cámara disponible.',
      'INFERENCE_ERROR'
    )
  }

  const requested = Number.isFinite(timestampMs) ? timestampMs : performance.now()
  lastTimestamp = Math.max(requested, lastTimestamp + 1)

  let output
  try {
    output = detector.detectForVideo(video, lastTimestamp)
  } catch (error) {
    // El frame puede fallar por WebGL, por un timestamp inválido o por memoria
    // de la GPU. Se conserva la causa real y no se confunde con WASM o modelo.
    throw inferenceFailed(error)
  }

  const landmarks = output?.landmarks?.[0]
  if (!landmarks || landmarks.length !== 33) {
    return { landmarks: null, worldLandmarks: null }
  }

  return {
    landmarks,
    // Se conserva worldLandmarks solo como referencia explícita. No se mezcla
    // con las coordenadas de imagen en el vector de 99 valores.
    worldLandmarks: output?.worldLandmarks?.[0] ?? null
  }
}

/**
 * Libera el modelo y la memoria asociada. Se llama al detener el análisis y
 * al desmontar la pantalla. La próxima sesión vuelve a inicializar.
 */
export function closePoseLandmarker() {
  if (landmarker?.close) {
    try {
      landmarker.close()
    } catch {
      // La limpieza nunca debe impedir que se detenga la cámara.
    }
  }
  landmarker = null
  delegate = null
  initPromise = null
  lastTimestamp = 0
}

export function isPoseLandmarkerReady() {
  return Boolean(landmarker)
}
