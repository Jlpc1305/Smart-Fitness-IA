import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Camera,
  CameraOff,
  CheckCircle2,
  CircleGauge,
  Download,
  FlipHorizontal2,
  Pause,
  Play,
  RefreshCw,
  ScanLine,
  ShieldAlert,
  Sparkles,
  Square,
  Video
} from 'lucide-react'
import { Badge, Button, Card } from '../components/UI'
import { useApp } from '../context/AppContext'
import { openCamera, stopStream } from '../services/camera'
import {
  closePoseLandmarker,
  detectLandmarks,
  getLandmarkerDelegate,
  getPoseLandmarker
} from '../services/pose'
import { assessPose, averageKneeAngle, jointAngles } from '../services/poseMath'
import { createSquatCounter, evaluateAsymmetry, SQUAT_STATES, SQUAT_STATE_LABELS } from '../services/squatCounter'
import { createFrameRecord, createPoseSession, createUpperBodyFrameRecord, downloadDatasetJSON } from '../services/poseDataset'
import { classifySquat } from '../services/squatClassifier'
import { extractPoseVector, normalizePoseVector } from '../services/poseVector'
import { clearCanvas, drawPose } from '../services/poseDrawing'
import {
  UPPER_BODY_CONNECTIONS,
  UPPER_BODY_DRAW_INDICES,
  UPPER_BODY_SHORT_LABELS,
  assessUpperBody,
  upperBodyAngles
} from '../services/upperBodyPose'

const TARGET_FPS = 15
const VIDEO_SAMPLE_INTERVAL = 1 / TARGET_FPS
const UI_REFRESH_MS = 120
const ASYMMETRY_THRESHOLD = 12

const POSE_RESULT_MESSAGES = Object.freeze({
  pending: 'Evaluando…',
  good: 'Postura probablemente correcta',
  review: 'Revisa tu postura',
  uncertain: 'Resultado incierto',
  unavailable: 'No se pudo evaluar la postura',
  error: 'Clasificador no disponible'
})

const MODES = Object.freeze({
  UPPER: 'upper',
  SQUAT: 'squat'
})

const MODE_LABELS = Object.freeze({
  [MODES.UPPER]: 'Tren superior (diagnóstico)',
  [MODES.SQUAT]: 'Sentadillas (cuerpo completo)'
})

// Títulos explícitos para no ocultar la causa real de un fallo técnico.
const TECHNICAL_ERROR_TITLES = Object.freeze({
  WASM_UNAVAILABLE: 'WASM no disponible',
  MODEL_UNAVAILABLE: 'Modelo .task no disponible',
  INIT_FAILED: 'Error de inicialización',
  INFERENCE_ERROR: 'Error de inferencia'
})

const technicalErrorTitle = (code) => TECHNICAL_ERROR_TITLES[code] || 'Error técnico'

const modelStateLabel = (state, code) => {
  if (state === 'ready') return 'Inicializado'
  if (state === 'loading') return 'Inicializando…'
  if (state === 'error') {
    if (code === 'WASM_UNAVAILABLE') return 'Error: WASM no disponible'
    if (code === 'MODEL_UNAVAILABLE') return 'Error: modelo .task no disponible'
    return 'Error de inicialización'
  }
  return 'No inicializado'
}

const EMPTY_METRICS = {
  mode: MODES.SQUAT,
  detected: false,
  lowVisibility: false,
  visibility: 0,
  leftKnee: null,
  rightKnee: null,
  averageKnee: null,
  asymmetry: null,
  asymmetryFlagged: false,
  leftElbow: null,
  rightElbow: null,
  upperBodyCount: 0,
  upperBodyMissing: [],
  upperVisibility: {},
  jointsReady: false,
  reps: 0,
  squatState: SQUAT_STATES.NO_DETECTION,
  squatStateLabel: SQUAT_STATE_LABELS[SQUAT_STATES.NO_DETECTION],
  fps: 0,
  delegate: '—',
  frameCount: 0,
  analyzedFrames: 0
}

// Ejemplo ilustrativo. No es una medición y no incluye "precisión" inventada.
const DEMO_SAMPLE = {
  leftKnee: 92,
  rightKnee: 96,
  note: 'Valores de ejemplo para explicar la pantalla. No provienen de MediaPipe ni de una red neuronal.'
}

const round1 = (value) => (Number.isFinite(value) ? Math.round(value * 10) / 10 : null)
const round2 = (value) => (Number.isFinite(value) ? Math.round(value * 100) / 100 : null)

function DiagnosticRow({ label, value, tone = 'muted' }) {
  return (
    <div className="diag-row">
      <span>{label}</span>
      <b className={`diag-${tone}`}>{value}</b>
    </div>
  )
}

export default function Technique() {
  const { routine, dataMode } = useApp()
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const streamRef = useRef(null)
  const rafRef = useRef(null)
  const runningRef = useRef(false)
  const landmarkerRef = useRef(null)
  const landmarkerInitRef = useRef(null)
  const analysisRun = useRef(0)
  const counterRef = useRef(null)
  const sessionsRef = useRef({ [MODES.UPPER]: null, [MODES.SQUAT]: null })
  const sessionStartRefs = useRef({ [MODES.UPPER]: 0, [MODES.SQUAT]: 0 })
  const analyzedRef = useRef({ [MODES.UPPER]: 0, [MODES.SQUAT]: 0 })
  const modeRef = useRef(MODES.SQUAT)
  const lastVideoTimeRef = useRef(-1)
  const lastInferenceAtRef = useRef(0)
  const lastFrameAtRef = useRef(0)
  const fpsRef = useRef(0)
  const publishAtRef = useRef(0)
  const noticeRef = useRef('')
  const delegateRef = useRef('—')
  const datasetWarnedRef = useRef(false)
  const mirroredRef = useRef(true)
  const lastFrameRef = useRef(null)
  const exerciseRef = useRef('sentadilla')
  const mountedRef = useRef(true)
  const cameraRequestRef = useRef(0)
  const fileRef = useRef(null)
  const bottomRef = useRef(null)
  const [videoProgress, setVideoProgress] = useState(null)
  const resultsVersion = useRef(0)
  const [videoFile, setVideoFile] = useState(null)
  const [fileReady, setFileReady] = useState(false)
  const [poseResults, setPoseResults] = useState([])

  const clearResults = () => {
    resultsVersion.current += 1
    bottomRef.current = null
    setPoseResults([])
  }

  const recordResult = useCallback((rep, bottom, fallbackTime) => {
    const version = resultsVersion.current
    const entry = { rep, time: bottom?.time ?? fallbackTime, status: bottom ? 'pending' : 'unavailable' }
    setPoseResults((previous) => [...previous, entry])
    if (!bottom) return
    const publish = (status) => {
      if (!mountedRef.current || resultsVersion.current !== version) return
      setPoseResults((previous) => previous.map((result) => (
        result.rep === rep ? { ...result, status } : result
      )))
    }
    classifySquat(bottom.vector).then(({ label, score }) => {
      const status = score < 0.65 ? 'uncertain' : label === 'good' ? 'good' : 'review'
      if (!mountedRef.current || resultsVersion.current !== version) return
      setPoseResults((previous) => previous.map((result) => (
        result.rep === rep ? { ...result, status, modelLabel: status === 'uncertain' ? null : label } : result
      )))
    }).catch(() => publish('error'))
  }, [])

  const [cameraStatus, setCameraStatus] = useState('idle') // idle | starting | active
  const [analysisStatus, setAnalysisStatus] = useState('idle') // idle | running | paused
  const [mode, setMode] = useState(MODES.SQUAT)
  const [modelState, setModelState] = useState('idle') // idle | loading | ready | error
  const [cameraError, setCameraError] = useState('')
  const [technicalError, setTechnicalError] = useState('')
  const [technicalErrorCode, setTechnicalErrorCode] = useState('')
  const [detectionNotice, setDetectionNotice] = useState('')
  const [datasetMessage, setDatasetMessage] = useState('')
  const [metrics, setMetrics] = useState(EMPTY_METRICS)
  const [mirrored, setMirrored] = useState(true)
  const [showDemo, setShowDemo] = useState(false)

  const exerciseName = routine?.ejercicios?.[0]?.nombre || 'Sin ejercicio'

  useEffect(() => {
    exerciseRef.current = exerciseName
  }, [exerciseName])

  useEffect(() => {
    mirroredRef.current = mirrored
  }, [mirrored])

  if (!counterRef.current) {
    counterRef.current = createSquatCounter()
  }

  const updateNotice = useCallback((text) => {
    if (noticeRef.current === text) return
    noticeRef.current = text
    setDetectionNotice(text)
  }, [])

  const publishMetrics = useCallback((next, { force = false } = {}) => {
    const now = typeof performance !== 'undefined' ? performance.now() : Date.now()
    if (!force && now - publishAtRef.current < UI_REFRESH_MS) return
    publishAtRef.current = now
    setMetrics(next)
  }, [])

  const ensureSession = useCallback(() => {
    const activeMode = modeRef.current
    if (sessionsRef.current[activeMode]) return sessionsRef.current[activeMode]
    sessionsRef.current[activeMode] = createPoseSession({
      exercise: activeMode === MODES.UPPER ? 'diagnóstico tren superior' : exerciseRef.current,
      mode: activeMode
    })
    sessionStartRefs.current[activeMode] = typeof performance !== 'undefined' ? performance.now() : Date.now()
    datasetWarnedRef.current = false
    setDatasetMessage('')
    return sessionsRef.current[activeMode]
  }, [])

  const handleUpperBody = useCallback((landmarks, now, analyzedFrames) => {
    const canvas = canvasRef.current
    const fps = Math.round(fpsRef.current)
    const delegate = delegateRef.current
    const currentSession = sessionsRef.current[MODES.UPPER]

    if (!landmarks) {
      lastFrameRef.current = null
      clearCanvas(canvas)
      updateNotice('Sin persona detectada. Colócate frente a la cámara manteniendo hombros, codos y muñecas visibles.')
      publishMetrics({
        ...EMPTY_METRICS,
        mode: MODES.UPPER,
        fps,
        delegate,
        frameCount: currentSession?.size ?? 0,
        analyzedFrames
      })
      return
    }

    const assessment = assessUpperBody(landmarks)
    const angles = upperBodyAngles(landmarks)

    lastFrameRef.current = { landmarks, angles, mode: MODES.UPPER }
    drawPose(canvas, videoRef.current, landmarks, {
      mirrored: mirroredRef.current,
      angles,
      landmarkFilter: UPPER_BODY_DRAW_INDICES,
      connections: UPPER_BODY_CONNECTIONS,
      angleMode: 'elbows'
    })

    updateNotice(assessment.lowVisibility ? assessment.message : '')

    const session = ensureSession()
    try {
      const record = createUpperBodyFrameRecord({
        frameIndex: session.size,
        timeMs: now - sessionStartRefs.current[MODES.UPPER],
        landmarks,
        angles,
        detection: assessment,
        mirrored: mirroredRef.current
      })
      const added = session.addFrame(record)
      if (!added.added && !datasetWarnedRef.current) {
        datasetWarnedRef.current = true
        setDatasetMessage(`Límite de ${session.maxFrames} frames alcanzado. Exporta el JSON y reinicia la sesión para continuar.`)
      }
    } catch {
      // Si faltan puntos del tren superior no se guarda la muestra; tampoco se
      // rellenan las piernas ni se inventan coordenadas.
    }

    publishMetrics({
      ...EMPTY_METRICS,
      mode: MODES.UPPER,
      detected: true,
      lowVisibility: assessment.lowVisibility,
      visibility: Math.round(assessment.visibility * 100),
      leftElbow: round1(angles.leftElbow),
      rightElbow: round1(angles.rightElbow),
      upperBodyCount: assessment.visibleCount,
      upperBodyMissing: assessment.missingRequired,
      upperVisibility: Object.fromEntries(
        UPPER_BODY_DRAW_INDICES.map((index) => [index, round2(landmarks[index]?.visibility)])
      ),
      jointsReady: assessment.anglesReady,
      fps,
      delegate,
      frameCount: session.size,
      analyzedFrames
    })
  }, [ensureSession, publishMetrics, updateNotice])

  const processPose = useCallback((landmarks, now) => {
    const activeMode = modeRef.current
    // Cuenta cada frame que llegó a analizarse, aunque no se guarde en el
    // dataset por falta de puntos visibles.
    analyzedRef.current[activeMode] += 1
    const analyzedFrames = analyzedRef.current[activeMode]

    if (activeMode === MODES.UPPER) {
      handleUpperBody(landmarks, now, analyzedFrames)
      return
    }

    const counter = counterRef.current
    const video = videoRef.current
    const sourceTime = video?.currentTime ?? 0
    const counterTime = fileRef.current ? sourceTime * 1000 : now
    const canvas = canvasRef.current
    const fps = Math.round(fpsRef.current)
    const delegate = delegateRef.current

    if (!landmarks) {
      const snap = counter.update({ detected: false, timestamp: counterTime })
      if (snap.state === SQUAT_STATES.NO_DETECTION) bottomRef.current = null
      lastFrameRef.current = null
      clearCanvas(canvas)
      updateNotice('Sin persona detectada. Colócate de cuerpo entero frente a la cámara y comprueba la iluminación.')
      publishMetrics({
        ...EMPTY_METRICS,
        reps: snap.reps,
        squatState: snap.state,
        squatStateLabel: snap.stateLabel,
        fps,
        delegate,
        frameCount: sessionsRef.current[MODES.SQUAT]?.size ?? 0,
        analyzedFrames
      })
      return
    }

    const assessment = assessPose(landmarks, { visibilityThreshold: 0.25 })
    const aspectRatio = video?.videoWidth && video.videoHeight ? video.videoWidth / video.videoHeight : 1
    const angles = jointAngles(landmarks, { aspectRatio })
    const asymmetry = evaluateAsymmetry(angles.leftKnee, angles.rightKnee, ASYMMETRY_THRESHOLD)

    // En una toma lateral se puede contar usando la pierna visible.
    // El clasificador conserva su propio filtro de todos los puntos requeridos.
    const leftKnee = [23, 25, 27].every((index) => !assessment.missing.includes(index))
      ? angles.leftKnee : null
    const rightKnee = [24, 26, 28].every((index) => !assessment.missing.includes(index))
      ? angles.rightKnee : null
    const canCount = fileRef.current ? leftKnee != null || rightKnee != null
      : leftKnee != null && rightKnee != null

    const snap = counter.update({
      leftKnee,
      rightKnee,
      detected: canCount,
      timestamp: counterTime
    })

    if (snap.state === SQUAT_STATES.READY || snap.state === SQUAT_STATES.NO_DETECTION) {
      bottomRef.current = null
    }
    const knee = averageKneeAngle(leftKnee, rightKnee)
    if (snap.state === SQUAT_STATES.BOTTOM && !assessment.lowVisibility &&
        knee != null && (!bottomRef.current || knee < bottomRef.current.knee)) {
      try {
        const normalized = normalizePoseVector(extractPoseVector(landmarks))
        if (normalized.normalized) {
          bottomRef.current = { knee, time: sourceTime, vector: normalized.vector }
        }
      } catch {
        // Una pose incompleta no se envía al clasificador.
      }
    }
    if (snap.counted) recordResult(snap.reps, bottomRef.current, sourceTime)
    if (snap.state === SQUAT_STATES.COMPLETED) bottomRef.current = null

    lastFrameRef.current = { landmarks, angles, mode: MODES.SQUAT }
    drawPose(canvas, videoRef.current, landmarks, {
      mirrored: mirroredRef.current,
      angles,
      angleMode: 'knees'
    })

    updateNotice(assessment.lowVisibility ? assessment.message : '')

    const session = ensureSession()
    try {
      const record = createFrameRecord({
        frameIndex: session.size,
        timeMs: now - sessionStartRefs.current[MODES.SQUAT],
        landmarks,
        angles,
        detection: assessment,
        counter: snap,
        mirrored: mirroredRef.current
      })
      const added = session.addFrame(record)
      if (!added.added && !datasetWarnedRef.current) {
        datasetWarnedRef.current = true
        setDatasetMessage(`Límite de ${session.maxFrames} frames alcanzado. Exporta el JSON y reinicia la sesión para continuar.`)
      }
    } catch {
      // Un frame con landmarks inválidos no se guarda; el análisis visual sigue.
    }

    publishMetrics({
      ...EMPTY_METRICS,
      mode: MODES.SQUAT,
      detected: assessment.detected,
      lowVisibility: assessment.lowVisibility,
      visibility: Math.round(assessment.visibility * 100),
      leftKnee: round1(angles.leftKnee),
      rightKnee: round1(angles.rightKnee),
      averageKnee: round1(averageKneeAngle(angles.leftKnee, angles.rightKnee)),
      asymmetry: round1(asymmetry.asymmetry),
      asymmetryFlagged: asymmetry.flagged,
      reps: snap.reps,
      squatState: snap.state,
      squatStateLabel: snap.stateLabel,
      fps,
      delegate,
      frameCount: session.size,
      analyzedFrames
    })
  }, [ensureSession, handleUpperBody, publishMetrics, recordResult, updateNotice])

  const finishVideo = useCallback(() => {
    runningRef.current = false
    if (rafRef.current != null) cancelAnimationFrame(rafRef.current)
    rafRef.current = null
    bottomRef.current = null
    closePoseLandmarker()
    landmarkerRef.current = null
    setAnalysisStatus('idle')
    setModelState('idle')
    setVideoProgress(100)
    setMetrics((current) => ({ ...current, reps: counterRef.current.reps }))
  }, [])

  const processTick = useCallback(async () => {
    if (!runningRef.current) return
    const activeRun = analysisRun.current
    rafRef.current = requestAnimationFrame(processTick)

    const video = videoRef.current
    if (!video || video.readyState < 2 || video.seeking) return
    const isFile = Boolean(fileRef.current)

    const now = typeof performance !== 'undefined' ? performance.now() : Date.now()
    if (!isFile && now - lastInferenceAtRef.current < 1000 / TARGET_FPS) return
    // Evita inferir dos veces el mismo frame del video.
    if (video.currentTime === lastVideoTimeRef.current) return

    lastInferenceAtRef.current = now

    if (lastFrameAtRef.current) {
      const instant = 1000 / Math.max(1, now - lastFrameAtRef.current)
      fpsRef.current = fpsRef.current ? fpsRef.current * 0.8 + instant * 0.2 : instant
    }
    lastFrameAtRef.current = now

    try {
      if (!landmarkerRef.current) {
        if (landmarkerInitRef.current === activeRun) return
        landmarkerInitRef.current = activeRun
        setModelState('loading')
        try {
          const detector = await getPoseLandmarker({ full: true })
          if (!detector || analysisRun.current !== activeRun) return
          landmarkerRef.current = detector
          delegateRef.current = getLandmarkerDelegate() || '—'
          setModelState('ready')
        } finally {
          if (landmarkerInitRef.current === activeRun) landmarkerInitRef.current = null
        }
        if (!runningRef.current) {
          closePoseLandmarker()
          landmarkerRef.current = null
          delegateRef.current = '—'
          setModelState('idle')
          return
        }
      }

      const frameTime = video.currentTime
      lastVideoTimeRef.current = frameTime
      const { landmarks } = detectLandmarks(landmarkerRef.current, video, isFile ? frameTime * 1000 : now)
      processPose(landmarks, now)

      if (isFile) {
        // Avanza solo tras procesar el fotograma: un equipo lento no omite muestras.
        const nextTime = frameTime + VIDEO_SAMPLE_INTERVAL
        if (nextTime >= video.duration) {
          finishVideo()
        } else {
          setVideoProgress(Math.floor(100 * nextTime / video.duration))
          video.currentTime = nextTime
        }
      }
    } catch (error) {
      if (analysisRun.current !== activeRun) return
      runningRef.current = false
      if (fileRef.current) video.pause()
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current)
      rafRef.current = null
      setAnalysisStatus('paused')
      setTechnicalError(error?.message || 'No se pudo analizar la imagen.')
      setTechnicalErrorCode(error?.code || '')
      setModelState((current) => (current === 'loading' ? 'error' : current))
      updateNotice(error?.message || 'No se pudo analizar la imagen.')
    }
  }, [finishVideo, processPose, updateNotice])

  const cancelLoop = useCallback(() => {
    if (rafRef.current != null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
  }, [])

  const redrawLastFrame = useCallback(() => {
    const frame = lastFrameRef.current
    if (!frame) return
    const isUpper = frame.mode === MODES.UPPER
    drawPose(canvasRef.current, videoRef.current, frame.landmarks, {
      mirrored: mirroredRef.current,
      angles: frame.angles,
      ...(isUpper
        ? {
          landmarkFilter: UPPER_BODY_DRAW_INDICES,
          connections: UPPER_BODY_CONNECTIONS,
          angleMode: 'elbows'
        }
        : { angleMode: 'knees' })
    })
  }, [])

  // Mantiene el esqueleto alineado si cambia el tamaño de la ventana mientras
  // el análisis está en pausa o el frame está congelado.
  useEffect(() => {
    window.addEventListener('resize', redrawLastFrame)
    return () => window.removeEventListener('resize', redrawLastFrame)
  }, [redrawLastFrame])

  useEffect(() => {
    redrawLastFrame()
  }, [mirrored, redrawLastFrame])

  const stopCamera = useCallback(({ silent = false } = {}) => {
    cameraRequestRef.current += 1
    analysisRun.current += 1
    runningRef.current = false
    cancelLoop()
    if (fileRef.current) videoRef.current?.pause()
    stopStream(streamRef.current, videoRef.current)
    streamRef.current = null
    closePoseLandmarker()
    landmarkerRef.current = null
    delegateRef.current = '—'
    setModelState('idle')
    lastVideoTimeRef.current = -1
    lastInferenceAtRef.current = 0
    lastFrameAtRef.current = 0
    fpsRef.current = 0
    counterRef.current?.reset()
    bottomRef.current = null
    analyzedRef.current[modeRef.current] = 0
    lastFrameRef.current = null
    clearCanvas(canvasRef.current)
    noticeRef.current = ''
    if (!silent) {
      setCameraStatus('idle')
      setAnalysisStatus('idle')
      setCameraError('')
      setTechnicalError('')
      setTechnicalErrorCode('')
      setDetectionNotice('')
      setMetrics({
        ...EMPTY_METRICS,
        mode: modeRef.current,
        frameCount: sessionsRef.current[modeRef.current]?.size ?? 0
      })
    }
  }, [cancelLoop])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      stopCamera({ silent: true })
      if (fileRef.current) URL.revokeObjectURL(fileRef.current.url)
      fileRef.current = null
    }
  }, [stopCamera])

  useEffect(() => {
    if (cameraStatus !== 'active') return
    const video = videoRef.current
    const stream = streamRef.current
    if (!video || !stream) return
    video.srcObject = stream
    const promise = video.play?.()
    if (promise?.catch) {
      promise.catch(() => {
        if (mountedRef.current) {
          setCameraError('La cámara se activó, pero el video no pudo reproducirse. Vuelve a intentarlo.')
        }
      })
    }
  }, [cameraStatus])

  const clearVideo = () => {
    if (!fileRef.current) return
    URL.revokeObjectURL(fileRef.current.url)
    fileRef.current = null
    setVideoFile(null)
    setFileReady(false)
    setVideoProgress(null)
  }

  const selectVideo = (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    stopCamera()
    clearVideo()
    clearResults()
    changeMode(MODES.SQUAT)
    const next = { name: file.name, url: URL.createObjectURL(file) }
    fileRef.current = next
    setFileReady(false)
    setVideoFile(next)
    setVideoProgress(null)
    setMirrored(false)
  }

  const startCamera = async () => {
    if (fileRef.current) {
      stopCamera()
      clearVideo()
    }
    clearResults()
    setCameraError('')
    setTechnicalError('')
    setTechnicalErrorCode('')
    setCameraStatus('starting')
    const request = cameraRequestRef.current + 1
    cameraRequestRef.current = request
    try {
      const stream = await openCamera()
      // Si el usuario detuvo la cámara mientras se pedía permiso, se libera
      // el stream recién obtenido y no se reactiva la interfaz.
      if (!mountedRef.current || cameraRequestRef.current !== request) {
        stopStream(stream)
        return
      }
      streamRef.current = stream
      setCameraStatus('active')
    } catch (error) {
      if (cameraRequestRef.current !== request) return
      stopStream(streamRef.current, videoRef.current)
      streamRef.current = null
      setCameraStatus('idle')
      setCameraError(
        error?.name === 'NotAllowedError'
          ? 'Permiso de cámara denegado. Habilítalo en el navegador o usa el ejemplo demo.'
          : 'No se pudo acceder a la cámara. Comprueba que no esté en uso por otra aplicación.'
      )
    }
  }

  const startAnalysis = () => {
    if ((cameraStatus !== 'active' && !fileRef.current) || !videoRef.current) {
      setCameraError('Activa la cámara para ejecutar el análisis real. También puedes consultar el ejemplo demo.')
      return
    }
    if (fileRef.current) {
      if (!Number.isFinite(videoRef.current.duration) || videoRef.current.duration <= 0) {
        setCameraError('Espera a que se cargue el video o selecciona un MP4 compatible.')
        return
      }
      videoRef.current.currentTime = 0
      setVideoProgress(0)
      counterRef.current.reset()
      clearResults()
      setMetrics(EMPTY_METRICS)
    }
    setShowDemo(false)
    setCameraError('')
    setTechnicalError('')
    setTechnicalErrorCode('')
    updateNotice('')
    if (landmarkerRef.current) setModelState('ready')
    ensureSession()
    analyzedRef.current[modeRef.current] = 0
    lastVideoTimeRef.current = -1
    lastInferenceAtRef.current = 0
    lastFrameAtRef.current = 0
    fpsRef.current = 0
    runningRef.current = true
    setAnalysisStatus('running')
    cancelLoop()
    rafRef.current = requestAnimationFrame(processTick)
  }

  const pauseAnalysis = () => {
    runningRef.current = false
    cancelLoop()
    if (fileRef.current) videoRef.current?.pause()
    setAnalysisStatus('paused')
  }

  const resumeAnalysis = () => {
    if (cameraStatus !== 'active' && !fileRef.current) return
    runningRef.current = true
    setTechnicalError('')
    setTechnicalErrorCode('')
    if (!fileRef.current) lastVideoTimeRef.current = -1
    lastInferenceAtRef.current = 0
    setAnalysisStatus('running')
    cancelLoop()
    rafRef.current = requestAnimationFrame(processTick)
  }

  // Detener el análisis no apaga la cámara, pero sí libera el modelo para que
  // una nueva sesión empiece con estado limpio.
  const stopAnalysis = () => {
    analysisRun.current += 1
    if (fileRef.current) videoRef.current?.pause()
    bottomRef.current = null
    runningRef.current = false
    cancelLoop()
    closePoseLandmarker()
    landmarkerRef.current = null
    delegateRef.current = '—'
    setModelState('idle')
    setTechnicalError('')
    setTechnicalErrorCode('')
    setAnalysisStatus('idle')
    setMetrics((current) => ({
      ...EMPTY_METRICS,
      mode: modeRef.current,
      reps: modeRef.current === MODES.SQUAT ? current.reps : 0,
      frameCount: sessionsRef.current[modeRef.current]?.size ?? 0
    }))
    updateNotice('')
  }

  const changeMode = (nextMode) => {
    if (nextMode === modeRef.current) return
    clearResults()
    modeRef.current = nextMode
    setMode(nextMode)
    analyzedRef.current[nextMode] = 0
    counterRef.current?.reset()
    lastFrameRef.current = null
    clearCanvas(canvasRef.current)
    updateNotice('')
    setTechnicalError('')
    setTechnicalErrorCode('')
    setDatasetMessage('')
    setMetrics({
      ...EMPTY_METRICS,
      mode: nextMode,
      delegate: delegateRef.current,
      frameCount: sessionsRef.current[nextMode]?.size ?? 0
    })
  }

  const resetCounter = () => {
    clearResults()
    counterRef.current?.reset()
    setMetrics((current) => ({
      ...current,
      reps: 0,
      squatState: SQUAT_STATES.NO_DETECTION,
      squatStateLabel: SQUAT_STATE_LABELS[SQUAT_STATES.NO_DETECTION]
    }))
    setDatasetMessage('Contador reiniciado. Las muestras del dataset se conservan hasta exportarlas.')
  }

  const beginNewSession = () => {
    const confirmed = typeof window === 'undefined' || typeof window.confirm !== 'function' ||
      window.confirm('Se descartarán las muestras de la sesión actual que no hayas exportado. ¿Continuar?')
    if (!confirmed) return
    clearResults()
    sessionsRef.current[modeRef.current] = null
    sessionStartRefs.current[modeRef.current] = 0
    analyzedRef.current[modeRef.current] = 0
    datasetWarnedRef.current = false
    counterRef.current?.reset()
    updateNotice('')
    setMetrics({ ...EMPTY_METRICS, mode: modeRef.current, delegate: delegateRef.current })
    setDatasetMessage(`Nueva sesión de ${MODE_LABELS[modeRef.current]} iniciada: contador y dataset vacíos.`)
  }

  const exportDataset = () => {
    const session = sessionsRef.current[modeRef.current]
    if (!session || !session.size) return
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    const notes = modeRef.current === MODES.UPPER
      ? 'Diagnóstico de tren superior. Vector propio de 21 valores; el vector de 99 solo se incluye si los 33 landmarks tenían coordenadas finitas. Las piernas no se rellenan.'
      : 'Muestras experimentales de sentadillas con vector de 99 valores normalizado.'
    downloadDatasetJSON(
      session.toJSON({ notes }),
      `smartfit-pose-${modeRef.current}-${stamp}.json`
    )
    setDatasetMessage(`Dataset de ${MODE_LABELS[modeRef.current]} exportado con ${session.size} frames. No se ha guardado nada de forma automática.`)
  }

  const liveLabel = useMemo(() => {
    if (videoFile && !fileReady) return 'PREPARANDO VIDEO'
    if (videoFile && analysisStatus === 'idle') return videoProgress === 100 ? 'VIDEO ANALIZADO' : 'VIDEO LISTO'
    if (cameraStatus !== 'active' && !videoFile) return 'CÁMARA INACTIVA'
    if (analysisStatus === 'idle') return 'CÁMARA ACTIVA · SIN ANÁLISIS'
    if (analysisStatus === 'paused') return 'ANÁLISIS EN PAUSA'
    if (!metrics.detected) return 'SIN PERSONA'
    if (mode === MODES.UPPER) {
      if (!metrics.jointsReady) return 'ARTICULACIONES INSUFICIENTES'
      if (metrics.lowVisibility) return 'VISIBILIDAD INSUFICIENTE'
      return 'TREN SUPERIOR DETECTADO'
    }
    if (metrics.lowVisibility) return 'VISIBILIDAD INSUFICIENTE'
    return 'MEDICIÓN REAL'
  }, [cameraStatus, videoFile, fileReady, videoProgress, analysisStatus, mode, metrics.detected, metrics.jointsReady, metrics.lowVisibility])

  const cameraActive = cameraStatus === 'active'
  const cameraStarting = cameraStatus === 'starting'
  const analysisRunning = analysisStatus === 'running'
  const classifiedCount = poseResults.filter(({ status }) => status === 'good' || status === 'review').length
  const pendingResults = poseResults.some(({ status }) => status === 'pending')

  const exportVideoReport = () => {
    downloadDatasetJSON({
      video: videoFile.name,
      modelo: 'Random Forest con aumento sintético',
      version_modelo: 'synthetic-aug-v1',
      clases_modelo: ['bad', 'good'],
      alcance: 'Postura cerca del punto más bajo de cada repetición detectada.',
      completado: true,
      repeticiones_detectadas: poseResults.length,
      repeticiones_con_resultado: classifiedCount,
      repeticiones: poseResults.map(({ rep, time, status, modelLabel }) => ({
        numero: rep,
        segundos: Number(time.toFixed(3)),
        estado: status,
        clase_modelo: modelLabel ?? null,
        resultado: POSE_RESULT_MESSAGES[status]
      }))
    }, 'smartfitness-resultados-video.json')
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <Badge tone="cyan"><ScanLine size={14} /> RF-03 · VISIÓN ARTIFICIAL</Badge>
          <h1>Análisis de Técnica con IA</h1>
          <p>Analiza un video de sentadillas o usa la cámara en directo.</p>
        </div>
        <div className="head-actions">
          <label className="btn btn-primary pose-file-label">
            <Video size={17} /> Subir video
            <input type="file" accept="video/*" onChange={selectVideo} aria-label="Subir video de sentadilla" />
          </label>
          <Button variant="ghost" onClick={cameraActive || cameraStarting ? () => stopCamera() : startCamera} disabled={cameraStarting}>
            {cameraActive || cameraStarting ? <CameraOff size={17} /> : <Camera size={17} />}
            {cameraActive || cameraStarting ? ' Detener cámara' : ' Activar cámara'}
          </Button>
          {analysisRunning || analysisStatus === 'paused' ? (
            <Button variant="ghost" onClick={stopAnalysis}>
              <Square size={16} /> Detener análisis
            </Button>
          ) : null}
          {analysisRunning ? (
            <Button onClick={pauseAnalysis}><Pause size={17} /> Pausar</Button>
          ) : analysisStatus === 'paused' ? (
            <Button onClick={resumeAnalysis} disabled={!cameraActive && !videoFile}><Play size={17} /> Reanudar</Button>
          ) : (
            <Button onClick={startAnalysis} disabled={!cameraActive && !fileReady}>
              <Sparkles size={17} /> Iniciar análisis
            </Button>
          )}
        </div>
      </div>

      <div className="mode-switch" role="group" aria-label="Modo de análisis">
        <button
          type="button"
          className={mode === MODES.UPPER ? 'active' : ''}
          aria-pressed={mode === MODES.UPPER}
          onClick={() => changeMode(MODES.UPPER)}
          disabled={Boolean(videoFile)}
        >
          <b>Tren superior</b>
          <span>Diagnóstico de cabeza, hombros y brazos</span>
        </button>
        <button
          type="button"
          className={mode === MODES.SQUAT ? 'active' : ''}
          aria-pressed={mode === MODES.SQUAT}
          onClick={() => changeMode(MODES.SQUAT)}
        >
          <b>Sentadillas</b>
          <span>Cuerpo completo y conteo experimental</span>
        </button>
      </div>

      {cameraError && <div className="notice"><ShieldAlert size={16} />{cameraError}</div>}

      <div className="tech-layout">
        <Card className="camera-card">
          <div className={`camera-stage${mirrored ? ' mirrored' : ''}`}>
            {cameraActive || cameraStarting || videoFile ? (
              <>
                <video
                  ref={videoRef}
                  src={videoFile?.url}
                  autoPlay={!videoFile}
                  preload="auto"
                  onLoadedMetadata={(event) => {
                    if (!fileRef.current) return
                    const duration = event.currentTarget.duration
                    const ready = Number.isFinite(duration) && duration > 0
                    setFileReady(ready)
                    setCameraError(ready ? '' : 'El video no tiene una duración que se pueda leer. Prueba un MP4.')
                  }}
                  playsInline
                  muted
                  onError={() => {
                    if (!fileRef.current) return
                    stopAnalysis()
                    setFileReady(false)
                    setCameraError('No se pudo abrir el video. Prueba un MP4 compatible.')
                  }}
                />
                <canvas ref={canvasRef} className="pose-canvas" aria-hidden="true" />
                <div className="camera-hud">
                  <Badge tone={metrics.detected && !metrics.lowVisibility ? 'cyan' : 'primary'}>{liveLabel}</Badge>
                  {analysisRunning && (
                    <span className="camera-fps">{videoFile ? videoProgress + '%' : metrics.fps + ' FPS'}</span>
                  )}
                </div>
                {cameraStarting && (
                  <div className="camera-empty">
                    <RefreshCw className="spin" size={46} />
                    <b>Solicitando permiso de cámara…</b>
                  </div>
                )}
                {detectionNotice && (
                  <div className="camera-alert" role="status">
                    <ShieldAlert size={16} />
                    <span>{detectionNotice}</span>
                  </div>
                )}
              </>
            ) : (
              <div className="camera-empty">
                <Video size={60} />
                <b>Cámara lista para análisis</b>
                <p>Activa la cámara para detectar 33 landmarks en tiempo real, o consulta el ejemplo demo.</p>
              </div>
            )}
          </div>
          <div className="camera-foot">
            {videoFile && <div className="pose-source">
              <span>{videoFile.name}</span>
              <Button variant="ghost" onClick={() => { stopCamera(); clearVideo(); clearResults() }}>Quitar video</Button>
            </div>}
            <span>{mode === MODES.UPPER ? 'Modo de análisis' : 'Ejercicio seleccionado'}</span>
            <b>{mode === MODES.UPPER ? MODE_LABELS[MODES.UPPER] : exerciseName}</b>
            <div className="camera-tools">
              <Button variant="ghost" onClick={() => setMirrored((value) => !value)} aria-pressed={mirrored}>
                <FlipHorizontal2 size={15} /> {mirrored ? 'Espejo activo' : 'Espejo apagado'}
              </Button>
            </div>
            <small>MediaPipe Pose Landmarker · modelo Full · modo VIDEO · {MODE_LABELS[mode]} · {metrics.delegate}</small>
          </div>
        </Card>

        <div className="tech-side">
          {mode === MODES.SQUAT && (
            <Card className="pose-results">
              <h3>Postura por repetición</h3>
              <p>Al terminar cada repetición, el modelo clasifica el fotograma del punto más bajo como Good o Bad. No distingue entre errores de espalda y talón ni califica toda la trayectoria. Colócate de perfil y muestra el cuerpo completo.</p>
              {videoFile && videoProgress !== null && (
                <progress aria-label="Progreso del video" max="100" value={videoProgress} />
              )}
              {videoFile && videoProgress === 100 && (
                <>
                  <p>{poseResults.length} detectadas · {classifiedCount} con resultado · {poseResults.length - classifiedCount} sin resultado concluyente</p>
                  <Button variant="ghost" onClick={exportVideoReport} disabled={pendingResults}>
                    <Download size={15} /> Descargar resultados
                  </Button>
                </>
              )}
              {poseResults.length ? (
                <ol aria-live="polite">
                {[...poseResults].reverse().map(({ rep, time, status, modelLabel }) => (
                  <li key={rep} className={'pose-result-' + status}>
                    <b>Repetición {rep}</b>
                      {videoFile && <button
                        type="button"
                        disabled={analysisStatus !== 'idle'}
                        onClick={() => {
                          videoRef.current.currentTime = time
                          lastFrameRef.current = null
                          clearCanvas(canvasRef.current)
                        }}
                      aria-label={'Ir al fotograma evaluado de la repetición ' + rep}
                    >Ver {Math.floor(time / 60)}:{String(Math.floor(time % 60)).padStart(2, '0')}</button>}
                    <span className="pose-result-status">{POSE_RESULT_MESSAGES[status]}</span>
                    {status === 'review' && modelLabel === 'bad' && <small>Clasificación del modelo: Bad. Sugiere revisar la postura; no identifica la causa concreta.</small>}
                    {status === 'review' && modelLabel === 'bad back' && <small>Clasificación sugerida por el modelo: Bad back (espalda).</small>}
                    {status === 'review' && modelLabel === 'bad heel' && <small>Clasificación sugerida por el modelo: Bad heel (talón).</small>}
                    {status === 'good' && <small>El modelo clasificó este fotograma como Good. Es una estimación del punto inferior, no una garantía de técnica correcta.</small>}
                    {status === 'uncertain' && <small>El modelo no tuvo señal suficiente para asignar una etiqueta confiable.</small>}
                    {status === 'unavailable' && <small>No se pudo analizar: faltó una pose válida en el punto más bajo.</small>}
                    {status === 'error' && <small>No se pudo cargar el clasificador en este dispositivo.</small>}
                    {status === 'pending' && <small>Evaluando el fotograma inferior de esta repetición…</small>}
                    <small>Instante revisado: {Math.floor(time / 60)}:{String(Math.floor(time % 60)).padStart(2, '0')}</small>
                    </li>
                  ))}
                </ol>
              ) : <p>Completa una sentadilla para ver el resultado aquí.</p>}
            </Card>
          )}
          <Card>
            <div className="tech-card-head">
              <h3>{videoFile ? 'Análisis del video' : 'Análisis en tiempo real'}</h3>
              <Badge tone="cyan">EXPERIMENTAL</Badge>
            </div>

            <div className="tech-score">
              {mode === MODES.UPPER ? (
                <>
                  <span className="score-ring">{metrics.upperBodyCount}/9</span>
                  <div>
                    <b>Landmarks superiores visibles</b>
                    <small>
                      {metrics.jointsReady
                        ? 'Ángulos de codo disponibles'
                        : metrics.detected
                          ? 'Faltan articulaciones para calcular ángulos'
                          : 'Sin pose detectada'}
                    </small>
                    <div><Badge tone={metrics.jointsReady ? 'cyan' : 'primary'}>{liveLabel}</Badge></div>
                  </div>
                </>
              ) : (
                <>
                  <span className="score-ring">{metrics.reps}</span>
                  <div>
                    <b>Repeticiones detectadas</b>
                    <small>{metrics.squatStateLabel}</small>
                    <div><Badge tone={metrics.detected ? 'cyan' : 'primary'}>{liveLabel}</Badge></div>
                  </div>
                </>
              )}
            </div>

            {detectionNotice && (
              <div className="error-box">
                <ShieldAlert size={16} />
                <div>
                  <b>Detección</b>
                  <p>{detectionNotice}</p>
                </div>
              </div>
            )}

            {!cameraActive && !showDemo && (
              <div className="good-box">
                <CheckCircle2 size={16} />
                <div>
                  <b>Sin datos de cámara</b>
                  <p>Activa la cámara o abre un video y pulsa “Iniciar análisis”.</p>
                  {mode === MODES.SQUAT && (
                    <button type="button" className="link-button" onClick={() => setShowDemo(true)}>Ver ejemplo demo</button>
                  )}
                </div>
              </div>
            )}

            {mode === MODES.UPPER ? (
              <div className="tech-stat-grid">
                <div><span>Codo izquierdo</span><b>{metrics.leftElbow == null ? '--' : `${Math.round(metrics.leftElbow)}°`}</b></div>
                <div><span>Codo derecho</span><b>{metrics.rightElbow == null ? '--' : `${Math.round(metrics.rightElbow)}°`}</b></div>
                <div><span>Ángulos disponibles</span><b>{metrics.jointsReady ? 'Sí' : 'No'}</b></div>
                <div><span>Visibilidad media</span><b>{metrics.detected ? `${metrics.visibility}%` : '--'}</b></div>
                <div><span>FPS (aprox.)</span><b>{analysisStatus === 'idle' ? '--' : metrics.fps}</b></div>
                <div><span>Frames analizados</span><b>{metrics.analyzedFrames}</b></div>
              </div>
            ) : (
              <div className="tech-stat-grid">
                <div><span>Rodilla izquierda</span><b>{metrics.leftKnee == null ? '--' : `${Math.round(metrics.leftKnee)}°`}</b></div>
                <div><span>Rodilla derecha</span><b>{metrics.rightKnee == null ? '--' : `${Math.round(metrics.rightKnee)}°`}</b></div>
                <div><span>Asimetría geométrica</span><b>{metrics.asymmetry == null ? '--' : `${Math.round(metrics.asymmetry)}°`}</b></div>
                <div><span>Visibilidad media</span><b>{metrics.detected ? `${metrics.visibility}%` : '--'}</b></div>
                <div><span>FPS (aprox.)</span><b>{analysisStatus === 'idle' ? '--' : metrics.fps}</b></div>
                <div><span>Frames en dataset</span><b>{metrics.frameCount}</b></div>
              </div>
            )}

            {mode === MODES.SQUAT && metrics.asymmetryFlagged && (
              <div className="error-box">
                <ShieldAlert size={16} />
                <div>
                  <b>Asimetría geométrica</b>
                  <p>Diferencia de rodillas superior a {ASYMMETRY_THRESHOLD}° en este frame. Es una señal experimental, no un diagnóstico ni una validación de técnica.</p>
                </div>
              </div>
            )}

            <p className="tech-hint">
              {mode === MODES.UPPER
                ? 'Modo diagnóstico: hombro → codo → muñeca. No exige rodillas ni tobillos y no valida la técnica del ejercicio.'
                : 'MediaPipe detecta la pose; el conteo y la asimetría son reglas geométricas. No existe todavía un clasificador MLP/LSTM entrenado.'}
            </p>
          </Card>

          {mode === MODES.UPPER && (
            <Card>
              <div className="tech-card-head">
                <h3>Diagnóstico MediaPipe</h3>
                <Badge tone="cyan">TREN SUPERIOR</Badge>
              </div>
              <div className="diag-list">
                <DiagnosticRow
                  label="Cámara"
                  value={cameraActive ? 'Activa' : cameraStarting ? 'Solicitando permiso…' : 'Inactiva'}
                  tone={cameraActive ? 'ok' : 'warn'}
                />
                <DiagnosticRow
                  label="Modelo"
                  value={modelState === 'ready'
                    ? `Inicializado (${metrics.delegate})`
                    : modelStateLabel(modelState, technicalErrorCode)}
                  tone={modelState === 'ready' ? 'ok' : modelState === 'error' ? 'bad' : 'warn'}
                />
                <DiagnosticRow
                  label="Inferencia"
                  value={technicalErrorCode === 'INFERENCE_ERROR'
                    ? 'Error de inferencia'
                    : analysisStatus === 'running' ? 'Ejecutando' : analysisStatus === 'paused' ? 'Pausada' : 'Detenida'}
                  tone={technicalErrorCode === 'INFERENCE_ERROR'
                    ? 'bad'
                    : analysisStatus === 'running' ? 'ok' : 'warn'}
                />
                <DiagnosticRow
                  label="Pose"
                  value={metrics.detected ? 'Detectada' : 'No detectada'}
                  tone={metrics.detected ? 'ok' : 'warn'}
                />
                <DiagnosticRow
                  label="Articulaciones"
                  value={metrics.jointsReady ? 'Suficientes para ángulos' : 'Insuficientes'}
                  tone={metrics.jointsReady ? 'ok' : 'warn'}
                />
                <DiagnosticRow label="Landmarks superiores" value={`${metrics.upperBodyCount} de 9 visibles`} tone="muted" />
                <DiagnosticRow label="FPS de inferencia" value={analysisStatus === 'running' ? metrics.fps : '--'} tone="muted" />
                <DiagnosticRow label="Frames analizados" value={metrics.analyzedFrames} tone="muted" />
              </div>

              {technicalError && (
                <div className="error-box">
                  <ShieldAlert size={16} />
                  <div>
                    <b>{technicalErrorTitle(technicalErrorCode)}</b>
                    <p>{technicalError}</p>
                  </div>
                </div>
              )}

              {metrics.detected && (
                <>
                  <div className="diag-subhead">Visibilidad por punto</div>
                  <div className="visibility-grid">
                    {UPPER_BODY_DRAW_INDICES.map((index) => {
                      const value = metrics.upperVisibility[index]
                      const visible = value != null && value >= 0.5
                      return (
                        <div key={index} className={`vis-chip${visible ? ' ok' : ' low'}`}>
                          <span>{UPPER_BODY_SHORT_LABELS[index]}</span>
                          <b>{value == null ? '--' : value.toFixed(2)}</b>
                        </div>
                      )
                    })}
                  </div>
                </>
              )}

              {metrics.upperBodyMissing.length > 0 && (
                <p className="tech-hint">
                  Puntos requeridos ausentes o con visibilidad &lt; 0.5:{' '}
                  {metrics.upperBodyMissing.map((index) => UPPER_BODY_SHORT_LABELS[index]).join(', ')}.
                </p>
              )}
            </Card>
          )}

          {showDemo && mode === MODES.SQUAT && (
            <Card className="tech-demo-card">
              <div className="tech-card-head">
                <h3>Ejemplo demo</h3>
                <Badge>DEMO ILUSTRATIVO</Badge>
              </div>
              <p className="tech-hint">{DEMO_SAMPLE.note}</p>
              <div className="tech-stat-grid">
                <div><span>Rodilla izquierda</span><b>{DEMO_SAMPLE.leftKnee}°</b></div>
                <div><span>Rodilla derecha</span><b>{DEMO_SAMPLE.rightKnee}°</b></div>
              </div>
              <small className="tech-muted">No es una precisión de modelo ni una medición real.</small>
            </Card>
          )}

          <Card>
            <div className="tech-card-head">
              <h3>Sesión y dataset</h3>
              <Badge tone="cyan">{mode === MODES.UPPER ? 'TREN SUPERIOR' : 'SENTADILLAS'} · {dataMode === 'real' ? 'REAL' : 'DEMO'}</Badge>
            </div>
            <p className="tech-hint">
              Las muestras viven solo en memoria. No se graba vídeo ni se envían landmarks a PostgreSQL, MongoDB o Gemini.
              {mode === MODES.UPPER
                ? ' El modo diagnóstico guarda un vector propio de 21 valores; el vector de 99 solo aparece cuando los 33 landmarks son finitos.'
                : ' Cada frame guarda el vector de 99 valores y su normalización.'}
            </p>
            <div className="tech-stat-grid compact">
              <div><span>Frames</span><b>{metrics.frameCount}</b></div>
              <div><span>Etiquetas humanas</span><b>Ninguna</b></div>
            </div>
            <div className="dataset-actions">
              <Button onClick={exportDataset} disabled={!metrics.frameCount}>
                <Download size={16} /> Exportar JSON
              </Button>
              {mode === MODES.SQUAT && (
                <Button variant="ghost" onClick={resetCounter}>
                  <RefreshCw size={16} /> Reiniciar conteo
                </Button>
              )}
              <Button variant="ghost" onClick={beginNewSession}>
                <Square size={14} /> Nueva sesión
              </Button>
            </div>
            {datasetMessage && <small className="tech-muted">{datasetMessage}</small>}
          </Card>

          <Card>
            <h3>Pipeline técnico</h3>
            {(mode === MODES.UPPER
              ? [
                'Cámara + frames continuos',
                'MediaPipe · 33 landmarks',
                'Filtro de tren superior (9 puntos)',
                'Ángulos hombro → codo → muñeca',
                'Vector diagnóstico de 21 valores',
                'Vector de 99 solo si hay 33 puntos finitos'
              ]
              : [
                'Cámara + frames continuos',
                'MediaPipe · 33 landmarks',
                'Vector de 99 valores',
                'Normalización por cadera',
                'Ángulos y máquina de estados',
                'Conteo experimental + exportación'
              ]).map((step, index) => (
              <div className="pipeline-row" key={step}>
                <span>{index + 1}</span><b>{step}</b><CheckCircle2 size={15} />
              </div>
            ))}
          </Card>
        </div>
      </div>

      <Card className="tech-note">
        <CircleGauge />
        <span>
          <b>Nota:</b> el análisis real usa MediaPipe Pose Landmarker en el navegador con un bucle
          <code> requestAnimationFrame</code> limitado a {TARGET_FPS} FPS. El <b>modo diagnóstico</b> solo
          evalúa cabeza, hombros, codos y muñecas: no exige rodillas ni tobillos. El conteo de sentadillas es
          <b> experimental</b>: una repetición completada no implica que la técnica sea correcta.
          El <b>ejemplo demo</b> muestra valores ilustrativos y nunca se etiqueta como medición real.
        </span>
      </Card>
    </div>
  )
}
