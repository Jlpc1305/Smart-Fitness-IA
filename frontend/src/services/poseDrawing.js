// Dibujo del esqueleto real sobre un <canvas> superpuesto al video.
//
// El video usa object-fit: contain. Por eso se calcula el rectángulo real que
// ocupa la imagen dentro del contenedor y se mapean las coordenadas
// normalizadas de MediaPipe a ese rectángulo. Así el esqueleto sigue alineado
// con cualquier relación de aspecto, tamaño de ventana o imagen espejada.

import { LANDMARK, POSE_CONNECTIONS } from './poseMath'

const LEFT_COLOR = '#4edea3'
const RIGHT_COLOR = '#4cd7f6'
const CENTER_COLOR = '#b9c6e4'
const LOW_COLOR = 'rgba(160, 174, 200, 0.45)'
const LABEL_BG = 'rgba(5, 12, 24, 0.82)'

const LEFT_INDICES = new Set([1, 2, 3, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 31])
const RIGHT_INDICES = new Set([4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32])

/**
 * Rectángulo que ocupa el video con object-fit: contain dentro del canvas.
 * Devuelve null si aún no hay dimensiones válidas.
 */
export function computeFitRect(containerWidth, containerHeight, videoWidth, videoHeight) {
  if (![containerWidth, containerHeight, videoWidth, videoHeight].every((value) => Number.isFinite(value) && value > 0)) {
    return null
  }
  const scale = Math.min(containerWidth / videoWidth, containerHeight / videoHeight)
  const width = videoWidth * scale
  const height = videoHeight * scale
  return {
    x: (containerWidth - width) / 2,
    y: (containerHeight - height) / 2,
    width,
    height,
    scale
  }
}

export function mapPoint(point, fitRect, mirrored = false) {
  if (!point || !fitRect) return null
  return {
    x: fitRect.x + (mirrored ? 1 - point.x : point.x) * fitRect.width,
    y: fitRect.y + point.y * fitRect.height
  }
}

const connectionColor = (from, to) => {
  if (LEFT_INDICES.has(from) && LEFT_INDICES.has(to)) return LEFT_COLOR
  if (RIGHT_INDICES.has(from) && RIGHT_INDICES.has(to)) return RIGHT_COLOR
  return CENTER_COLOR
}

const isVisible = (point, threshold) => (
  Boolean(point) && Number.isFinite(point.visibility) && point.visibility >= threshold
)

function drawArc(ctx, knee, hip, ankle, radius, color) {
  const a1 = Math.atan2(hip.y - knee.y, hip.x - knee.x)
  const a2 = Math.atan2(ankle.y - knee.y, ankle.x - knee.x)
  let delta = a2 - a1
  while (delta > Math.PI) delta -= Math.PI * 2
  while (delta < -Math.PI) delta += Math.PI * 2

  ctx.beginPath()
  ctx.strokeStyle = color
  ctx.lineWidth = 2
  ctx.globalAlpha = 0.75
  ctx.arc(knee.x, knee.y, radius, a1, a1 + delta, delta < 0)
  ctx.stroke()
  ctx.globalAlpha = 1
}

function drawLabel(ctx, point, text, color) {
  ctx.font = '700 12px system-ui, -apple-system, Segoe UI, sans-serif'
  const metrics = ctx.measureText(text)
  const paddingX = 6
  const width = metrics.width + paddingX * 2
  const height = 20
  const x = point.x - width / 2
  const y = point.y - height / 2

  ctx.fillStyle = LABEL_BG
  ctx.beginPath()
  if (typeof ctx.roundRect === 'function') {
    ctx.roundRect(x, y, width, height, 5)
  } else {
    ctx.rect(x, y, width, height)
  }
  ctx.fill()

  ctx.fillStyle = color
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(text, point.x, point.y + 1)
}

/**
 * Redibuja el canvas completo. Debe llamarse con el canvas ya montado.
 *
 * - `angles` usa la forma devuelta por jointAngles() o upperBodyAngles().
 * - `landmarkFilter` limita qué articulaciones se dibujan (modo diagnóstico).
 * - `connections` permite usar solo las conexiones del tren superior.
 * - `angleMode` elige rodillas o codos.
 */
export function drawPose(canvas, video, landmarks, {
  mirrored = true,
  angles = {},
  visibilityThreshold = 0.5,
  landmarkFilter = null,
  connections = POSE_CONNECTIONS,
  angleMode = 'knees'
} = {}) {
  if (!canvas || !canvas.getContext) return

  const rect = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : null
  const cssWidth = rect?.width || canvas.clientWidth
  const cssHeight = rect?.height || canvas.clientHeight
  if (!cssWidth || !cssHeight) return

  const dpr = typeof window !== 'undefined' && window.devicePixelRatio ? window.devicePixelRatio : 1
  const pixelWidth = Math.round(cssWidth * dpr)
  const pixelHeight = Math.round(cssHeight * dpr)
  if (canvas.width !== pixelWidth) canvas.width = pixelWidth
  if (canvas.height !== pixelHeight) canvas.height = pixelHeight

  const ctx = canvas.getContext('2d')
  if (!ctx) return

  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, cssWidth, cssHeight)

  if (!Array.isArray(landmarks) || landmarks.length !== 33) return

  const videoWidth = video?.videoWidth
  const videoHeight = video?.videoHeight
  const fitRect = computeFitRect(cssWidth, cssHeight, videoWidth, videoHeight)
  if (!fitRect) return

  const allowed = landmarkFilter ? new Set(landmarkFilter) : null
  const shouldDraw = (index) => !allowed || allowed.has(index)
  const mapped = landmarks.map((point) => mapPoint(point, fitRect, mirrored))

  // Conexiones del esqueleto.
  connections.forEach(([from, to]) => {
    if (!shouldDraw(from) || !shouldDraw(to)) return
    const a = landmarks[from]
    const b = landmarks[to]
    if (!isVisible(a, visibilityThreshold) || !isVisible(b, visibilityThreshold)) return
    ctx.beginPath()
    ctx.strokeStyle = connectionColor(from, to)
    ctx.lineWidth = 2.5
    ctx.lineCap = 'round'
    ctx.globalAlpha = 0.9
    ctx.moveTo(mapped[from].x, mapped[from].y)
    ctx.lineTo(mapped[to].x, mapped[to].y)
    ctx.stroke()
    ctx.globalAlpha = 1
  })

  // Articulaciones relevantes con un punto algo mayor.
  const emphasized = new Set([
    LANDMARK.LEFT_SHOULDER, LANDMARK.RIGHT_SHOULDER,
    LANDMARK.LEFT_ELBOW, LANDMARK.RIGHT_ELBOW,
    LANDMARK.LEFT_HIP, LANDMARK.RIGHT_HIP,
    LANDMARK.LEFT_KNEE, LANDMARK.RIGHT_KNEE,
    LANDMARK.LEFT_ANKLE, LANDMARK.RIGHT_ANKLE
  ])

  landmarks.forEach((landmark, index) => {
    if (!shouldDraw(index)) return
    const point = mapped[index]
    if (!point) return
    const visible = isVisible(landmark, visibilityThreshold)
    ctx.beginPath()
    ctx.fillStyle = visible
      ? (LEFT_INDICES.has(index) ? LEFT_COLOR : RIGHT_INDICES.has(index) ? RIGHT_COLOR : CENTER_COLOR)
      : LOW_COLOR
    ctx.arc(point.x, point.y, emphasized.has(index) ? 6 : 3.5, 0, Math.PI * 2)
    ctx.fill()
  })

  // Ángulos articulares y arcos. Solo si hay visibilidad suficiente en las
  // tres articulaciones que forman el ángulo.
  const anglePoints = angleMode === 'elbows'
    ? [
      { side: 'izq', vertex: 13, a: 11, b: 15, value: angles?.leftElbow, color: LEFT_COLOR },
      { side: 'der', vertex: 14, a: 12, b: 16, value: angles?.rightElbow, color: RIGHT_COLOR }
    ]
    : angleMode === 'knees'
      ? [
        { side: 'izq', vertex: 25, a: 23, b: 27, value: angles?.leftKnee, color: LEFT_COLOR },
        { side: 'der', vertex: 26, a: 24, b: 28, value: angles?.rightKnee, color: RIGHT_COLOR }
      ]
      : []

  anglePoints.forEach(({ side, vertex, a, b, value, color }) => {
    if (!Number.isFinite(value)) return
    if (!shouldDraw(vertex)) return
    if (![vertex, a, b].every((index) => isVisible(landmarks[index], visibilityThreshold))) return

    drawArc(ctx, mapped[vertex], mapped[a], mapped[b], 26, color)
    drawLabel(ctx, { x: mapped[vertex].x, y: mapped[vertex].y + 34 }, `${side} ${Math.round(value)}°`, color)
  })
}

export function clearCanvas(canvas) {
  if (!canvas || !canvas.getContext) return
  const ctx = canvas.getContext('2d')
  if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height)
}
