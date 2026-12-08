const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
const CSRF_COOKIE = 'sf_csrf'
const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

const readCookie = (name) => {
  if (typeof document === 'undefined') return ''
  return document.cookie
    .split('; ')
    .find((entry) => entry.startsWith(`${name}=`))
    ?.slice(name.length + 1) || ''
}

async function request(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  const csrfToken = readCookie(CSRF_COOKIE)
  const headers = {
    Accept: 'application/json',
    ...(options.body ? { 'Content-Type': 'application/json' } : {}),
    ...(UNSAFE_METHODS.has(method) && csrfToken ? { 'X-CSRF-Token': csrfToken } : {}),
    ...(options.headers || {})
  }

  const response = await fetch(`${BASE}${path}`, {
    credentials: 'include',
    ...options,
    headers
  })

  if (!response.ok) {
    let detail = ''
    try {
      const data = await response.json()
      detail = data?.detail ?? data?.message ?? data
    } catch {
      detail = await response.text().catch(() => '')
    }
    const message = typeof detail === 'string' ? detail : JSON.stringify(detail)
    const error = new Error(message || `HTTP ${response.status}`)
    error.status = response.status
    if (response.status === 401 && typeof window !== 'undefined') {
      window.dispatchEvent(new Event('sf:unauthorized'))
    }
    throw error
  }

  const text = await response.text()
  return text ? JSON.parse(text) : null
}

export const api = {
  health: () => request('/api/health'),
  me: () => request('/api/auth/me'),
  login: (payload) => request('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  register: (payload) => request('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  updateProfile: (payload) => request('/api/profile', { method: 'PUT', body: JSON.stringify(payload) }),
  routines: () => request('/api/routines'),
  routine: (id) => request(`/api/routines/${id}`),
  createRoutine: (payload) => request('/api/routines', { method: 'POST', body: JSON.stringify(payload) }),
  updateRoutine: (id, payload) => request(`/api/routines/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  exercises: () => request('/api/exercises'),
  workouts: () => request('/api/workouts'),
  workout: (id) => request(`/api/workouts/${id}`),
  createWorkout: (payload) => request('/api/workouts', { method: 'POST', body: JSON.stringify(payload) }),
  progressSummary: () => request('/api/progress/summary'),
  coach: (payload) => request('/api/ai/coach', { method: 'POST', body: JSON.stringify(payload) }),
  generateRoutine: (payload) => request('/api/ai/routine', { method: 'POST', body: JSON.stringify(payload) }),
  analyzeProgress: (payload) => request('/api/ai/progress', { method: 'POST', body: JSON.stringify(payload) })
}
