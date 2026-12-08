// Comprueba que MediaPipe se sirve con recursos locales y que no vuelve a
// aparecer la URL del CDN que devolvía 404. No sustituye la prueba física de
// la cámara, pero detecta una regresión de configuración en CI.
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { MEDIAPIPE_VERSION, POSE_MODEL_URL, POSE_WASM_ROOT } from '../services/pose'

// Vitest se ejecuta con cwd = frontend (ver vitest.config.js).
const wasmDir = resolve(process.cwd(), 'public/mediapipe/wasm')
const packageWasmDir = resolve(process.cwd(), 'node_modules/@mediapipe/tasks-vision/wasm')
const modelFile = resolve(process.cwd(), 'public/mediapipe/models/pose_landmarker_lite.task')
const MODEL_SIZE = 5777746
const MODEL_SHA256 = '59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a'

const WASM_FILES = [
  'vision_wasm_internal.js',
  'vision_wasm_internal.wasm',
  'vision_wasm_module_internal.js',
  'vision_wasm_module_internal.wasm',
  'vision_wasm_nosimd_internal.js',
  'vision_wasm_nosimd_internal.wasm'
]

const sha256 = (filePath) => createHash('sha256').update(readFileSync(filePath)).digest('hex')

const readJson = (relativePath) => JSON.parse(
  readFileSync(resolve(process.cwd(), relativePath), 'utf8')
)

describe('recursos locales de MediaPipe', () => {
  it('no usa el CDN de jsDelivr ni el modelo remoto en el servicio de pose', () => {
    const source = readFileSync(resolve(process.cwd(), 'src/services/pose.js'), 'utf8')
    expect(source).not.toMatch(/cdn\.jsdelivr\.net/i)
    expect(source).not.toMatch(/storage\.googleapis\.com/i)
    expect(source).not.toMatch(/tasks-vision@/)
    expect(source).toMatch(/mediapipe/)
    expect(source).toMatch(/models/)
  })

  it('fija la misma versión en el código, package.json y el paquete instalado', () => {
    const packageJson = readJson('package.json')
    const installed = readJson('node_modules/@mediapipe/tasks-vision/package.json')
    expect(packageJson.dependencies['@mediapipe/tasks-vision']).toBe('0.10.35')
    expect(MEDIAPIPE_VERSION).toBe('0.10.35')
    expect(installed.version).toBe(MEDIAPIPE_VERSION)
  })

  it('resuelve las rutas de WASM y modelo dentro de la aplicación local', () => {
    expect(POSE_WASM_ROOT.endsWith('/mediapipe/wasm')).toBe(true)
    expect(POSE_WASM_ROOT.startsWith('http')).toBe(false)
    expect(POSE_MODEL_URL.endsWith('/mediapipe/models/pose_landmarker_lite.task')).toBe(true)
    expect(POSE_MODEL_URL.startsWith('http')).toBe(false)
  })

  it('incluye el modelo .task local con el tamaño y hash esperados', () => {
    expect(existsSync(modelFile), 'falta public/mediapipe/models/pose_landmarker_lite.task').toBe(true)
    expect(statSync(modelFile).size).toBe(MODEL_SIZE)
    expect(sha256(modelFile)).toBe(MODEL_SHA256)
  })

  it('el modelo .task es un bundle real con detectores TFLite, no HTML', () => {
    const buffer = readFileSync(modelFile)
    expect(buffer.subarray(0, 4)).toEqual(Buffer.from([0x00, 0x00, 0x50, 0x4b]))
    expect(buffer.subarray(0, 200).toString('utf8').toLowerCase()).not.toContain('<html')
    expect(buffer.includes(Buffer.from('pose_detector.tflite'))).toBe(true)
    expect(buffer.includes(Buffer.from('pose_landmarks_detector.tflite'))).toBe(true)
    expect(buffer.includes(Buffer.from('TFL3'))).toBe(true)
  })

  it('incluye los seis archivos WASM con el mismo contenido que el paquete instalado', () => {
    for (const file of WASM_FILES) {
      const local = join(wasmDir, file)
      const original = join(packageWasmDir, file)
      expect(existsSync(local), `falta ${file} en public/mediapipe/wasm`).toBe(true)
      expect(existsSync(original), `falta ${file} en el paquete instalado`).toBe(true)
      expect(statSync(local).size).toBeGreaterThan(0)
      expect(sha256(local)).toBe(sha256(original))
    }
  })

  it('entrega binarios WASM válidos y JS que no es el fallback HTML de Vite', () => {
    for (const file of WASM_FILES) {
      const buffer = readFileSync(join(wasmDir, file))
      if (file.endsWith('.wasm')) {
        expect(buffer.subarray(0, 4)).toEqual(Buffer.from([0x00, 0x61, 0x73, 0x6d]))
      } else {
        const head = buffer.subarray(0, 200).toString('utf8').toLowerCase()
        expect(head).not.toContain('<html')
        expect(head).not.toContain('<!doctype')
      }
    }
  })
})
