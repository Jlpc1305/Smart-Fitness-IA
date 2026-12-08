import { createReadStream, statSync } from 'node:fs'
import { resolve, sep } from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Vite no conoce la extensión .task y la sirve sin Content-Type. El modelo de
// MediaPipe debe entregarse como binario, tanto en `vite` como en `vite preview`.
const MEDIAPIPE_TASK_MIME = 'application/octet-stream'
const MEDIAPIPE_TASK_DIR = 'mediapipe/models'

function serveMediaPipeTasks(rootDir, base) {
  const publicRoot = resolve(rootDir)
  const normalizedBase = base.endsWith('/') ? base : `${base}/`

  return (req, res, next) => {
    const pathname = (req.url || '').split('?')[0]
    const relative = pathname.startsWith(normalizedBase)
      ? pathname.slice(normalizedBase.length)
      : pathname.replace(/^\//, '')

    if (!relative.startsWith(`${MEDIAPIPE_TASK_DIR}/`) || !relative.endsWith('.task')) {
      return next()
    }

    const filePath = resolve(publicRoot, relative)
    if (!filePath.startsWith(`${publicRoot}${sep}`)) return next()

    try {
      const { size } = statSync(filePath)
      res.statusCode = 200
      res.setHeader('Content-Type', MEDIAPIPE_TASK_MIME)
      res.setHeader('Content-Length', size)
      createReadStream(filePath).pipe(res)
    } catch {
      next()
    }
  }
}

function mediaPipeTaskMime() {
  return {
    name: 'smartfit-mediapipe-task-mime',
    configureServer(server) {
      server.middlewares.use(
        serveMediaPipeTasks(resolve(server.config.root, 'public'), server.config.base)
      )
    },
    configurePreviewServer(server) {
      server.middlewares.use(
        serveMediaPipeTasks(resolve(server.config.root, server.config.build.outDir), server.config.base)
      )
    }
  }
}

export default defineConfig({
  plugins: [react(), mediaPipeTaskMime()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': 'http://localhost:8000'
    }
  }
})
