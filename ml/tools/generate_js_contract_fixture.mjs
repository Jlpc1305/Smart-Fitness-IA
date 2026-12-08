// Genera un fixture JSON ejecutando el codigo JavaScript REAL del frontend.
//
// No modifica el frontend: esbuild empaqueta `poseVector.js` (que importa
// `poseMath.js`) en memoria y el resultado se importa como modulo ESM. El
// fixture se versiona para que pytest pueda comparar Python contra JavaScript
// sin necesitar Node en cada ejecucion de pruebas.
//
// Uso (desde la raiz del proyecto):
//   node ml/tools/generate_js_contract_fixture.mjs
//
// Requiere las dependencias ya instaladas del frontend (esbuild viene con Vite).

import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const projectRoot = resolve(here, '..', '..')
const frontendRoot = resolve(projectRoot, 'frontend')
const entryPoint = resolve(frontendRoot, 'src', 'services', 'poseVector.js')
const esbuildPath = resolve(frontendRoot, 'node_modules', 'esbuild', 'lib', 'main.js')
const outFile = resolve(here, '..', 'tests', 'fixtures', 'js_contract_fixture.json')

const { build } = await import(pathToFileURL(esbuildPath).href)
const bundled = await build({
  entryPoints: [entryPoint],
  absWorkingDir: frontendRoot,
  bundle: true,
  write: false,
  format: 'esm',
  platform: 'neutral',
  target: 'es2020',
  logLevel: 'silent'
})

const source = bundled.outputFiles[0].text
const moduleUrl = `data:text/javascript;base64,${Buffer.from(source).toString('base64')}`
const poseVector = await import(moduleUrl)

const {
  PREPROCESSING_VERSION,
  POSE_VECTOR_LENGTH,
  extractPoseVector,
  normalizePoseVector,
  validatePoseVector
} = poseVector

const round = (value, decimals = 6) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return null
  const factor = 10 ** decimals
  return Math.round(value * factor) / factor
}

function makeLandmarks() {
  const landmarks = []
  for (let index = 0; index < 33; index += 1) {
    landmarks.push({
      x: 0.5 + ((index % 5) - 2) * 0.01,
      y: 0.1 + index * 0.02,
      z: ((index % 7) - 3) * 0.005,
      visibility: 0.9
    })
  }

  // Geometria de referencia: hombros en y=0.30, caderas en y=0.60.
  landmarks[11] = { x: 0.40, y: 0.30, z: 0.01, visibility: 0.95 } // left_shoulder
  landmarks[12] = { x: 0.60, y: 0.30, z: -0.01, visibility: 0.95 } // right_shoulder
  landmarks[23] = { x: 0.42, y: 0.60, z: 0.02, visibility: 0.95 } // left_hip
  landmarks[24] = { x: 0.58, y: 0.60, z: -0.02, visibility: 0.95 } // right_hip
  landmarks[25] = { x: 0.44, y: 0.75, z: 0.01, visibility: 0.9 } // left_knee
  landmarks[26] = { x: 0.56, y: 0.75, z: -0.01, visibility: 0.9 } // right_knee
  landmarks[27] = { x: 0.44, y: 0.92, z: 0.02, visibility: 0.9 } // left_ankle
  landmarks[28] = { x: 0.56, y: 0.92, z: -0.02, visibility: 0.9 } // right_ankle
  landmarks[29] = { x: 0.43, y: 0.97, z: 0.0, visibility: 0.85 } // left_heel
  landmarks[30] = { x: 0.57, y: 0.97, z: 0.0, visibility: 0.85 } // right_heel
  landmarks[31] = { x: 0.38, y: 0.99, z: 0.01, visibility: 0.8 } // left_foot_index
  landmarks[32] = { x: 0.62, y: 0.99, z: -0.01, visibility: 0.8 } // right_foot_index
  return landmarks
}

function transform(landmarks, { scale = 1, dx = 0, dy = 0, dz = 0 } = {}) {
  return landmarks.map((point) => ({
    x: point.x * scale + dx,
    y: point.y * scale + dy,
    z: point.z * scale + dz,
    visibility: point.visibility
  }))
}

function caseWith(name, landmarks, notes) {
  const vector = extractPoseVector(landmarks)
  const normalization = normalizePoseVector(vector)
  return {
    name,
    notes,
    landmarks,
    vector,
    normalization: {
      ...normalization,
      vector: [...normalization.vector]
    },
    validation: validatePoseVector(vector)
  }
}

const base = makeLandmarks()

// Caso degenerado: hombros y caderas comparten el punto medio -> respaldo de
// anchura de cadera. La distancia del torso es 0.
const degenerateTorso = base.map((point) => ({ ...point }))
degenerateTorso[11] = { x: 0.5, y: 0.6, z: 0.0, visibility: 0.95 }
degenerateTorso[12] = { x: 0.5, y: 0.6, z: 0.0, visibility: 0.95 }

// Caso sin escala posible: hombros y caderas coinciden y la anchura es 0.
const zeroScale = base.map((point) => ({ ...point }))
for (const index of [11, 12, 23, 24]) {
  zeroScale[index] = { x: 0.5, y: 0.5, z: 0.0, visibility: 0.95 }
}

// Caso Z: el torso solo se separa en profundidad. Como useZForScale=false, la
// escala debe seguir siendo la misma que en `base`.
const zOnly = base.map((point) => ({ ...point }))
zOnly[11] = { ...zOnly[11], z: 0.5 }
zOnly[12] = { ...zOnly[12], z: -0.5 }

const vectorWithNaN = [...extractPoseVector(base)]
vectorWithNaN[5] = NaN

const wrongLength = extractPoseVector(base).slice(0, 98)

const cases = [
  caseWith('base', base, 'Pose de referencia con hombros y caderas separados.'),
  caseWith(
    'translated_scaled',
    transform(base, { scale: 1.7, dx: 0.2, dy: -0.1, dz: 0.05 }),
    'Misma pose trasladada y escalada: la normalizacion debe ser invariante.'
  ),
  caseWith(
    'degenerate_torso_fallback',
    degenerateTorso,
    'Torso de altura cero: se usa la anchura de cadera como escala.'
  ),
  caseWith(
    'zero_scale',
    zeroScale,
    'Sin torso ni anchura de cadera: normalized=false, scale=0, sin NaN.'
  ),
  caseWith(
    'z_only_separation',
    zOnly,
    'Separacion solo en Z: useZForScale=false mantiene la escala 2D.'
  )
]

for (const item of cases) {
  item.vector = item.vector.map((value) => round(value, 12))
  item.normalization.vector = item.normalization.vector.map((value) => round(value, 12))
}

const baseVector = extractPoseVector(base)
const baseRounded = baseVector.map((value) => round(value, 6))
const normalizedFromRounded = normalizePoseVector(baseRounded)

const payload = {
  generated_by: 'ml/tools/generate_js_contract_fixture.mjs',
  source: 'frontend/src/services/poseVector.js',
  mediapipe_landmarks: 'normalized image landmarks (not worldLandmarks)',
  preprocessing_version: PREPROCESSING_VERSION,
  vector_length: POSE_VECTOR_LENGTH,
  cases,
  invalid_cases: [
    {
      name: 'vector_with_nan',
      notes: 'JSON serializa NaN como null; Python tambien debe rechazarlo.',
      vector: vectorWithNaN.map((value) => (Number.isFinite(value) ? value : null)),
      validation: validatePoseVector(vectorWithNaN)
    },
    {
      name: 'wrong_length',
      notes: '98 valores en lugar de 99.',
      vector: wrongLength,
      validation: validatePoseVector(wrongLength)
    }
  ],
  frontend_export_compatibility: {
    notes: 'poseDataset.js redondea el vector crudo a 6 decimales antes de exportar. '
      + 'Al recomputar la normalizacion desde ese vector redondeado, el resultado '
      + 'debe coincidir con normalized_vector dentro de la tolerancia documentada.',
    raw_vector: baseVector,
    raw_vector_rounded_6: baseRounded,
    normalized_from_raw_rounded: normalizedFromRounded.vector,
    normalization: {
      scale: normalizedFromRounded.scale,
      center: normalizedFromRounded.center,
      scale_source: normalizedFromRounded.scaleSource,
      normalized: normalizedFromRounded.normalized
    },
    expected_normalized_rounded_6: normalizedFromRounded.vector.map((value) => round(value, 6))
  }
}

mkdirSync(dirname(outFile), { recursive: true })
writeFileSync(outFile, `${JSON.stringify(payload, null, 2)}\n`, 'utf8')
console.log(`fixture escrito en ${outFile}`)
console.log(`casos: ${cases.length}, invalidos: ${payload.invalid_cases.length}`)
