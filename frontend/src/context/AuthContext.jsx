import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { defaultUser } from '../data/demo'
import { api } from '../services/api'

const AuthContext = createContext(null)
const DEMO_KEY = 'sf_demo'

const DEFAULT_AUTH = {
  status: 'demo',
  user: defaultUser,
  login: async () => { throw new Error('Autenticación no disponible en este contexto.') },
  register: async () => { throw new Error('Autenticación no disponible en este contexto.') },
  logout: async () => {},
  enterDemo: () => {},
  expireSession: () => {},
  updateProfile: async () => { throw new Error('Autenticación no disponible en este contexto.') }
}

export function AuthProvider({ children }) {
  const [status, setStatus] = useState(() => (
    typeof sessionStorage !== 'undefined' && sessionStorage.getItem(DEMO_KEY) === '1'
      ? 'demo'
      : 'loading'
  ))
  const [user, setUser] = useState(() => (
    typeof sessionStorage !== 'undefined' && sessionStorage.getItem(DEMO_KEY) === '1'
      ? defaultUser
      : null
  ))

  useEffect(() => {
    if (status !== 'loading') return undefined
    let active = true
    api.me()
      .then((data) => {
        if (!active) return
        localStorage.removeItem('sf_user')
        setUser(data?.user ?? null)
        setStatus(data?.user ? 'authenticated' : 'guest')
      })
      .catch((error) => {
        if (!active) return
        if (error?.status && error.status !== 401) {
          console.warn('No se pudo comprobar la sesión:', error.message)
        }
        setStatus('guest')
      })
    return () => { active = false }
  }, [status])

  const clearDemo = () => {
    if (typeof sessionStorage !== 'undefined') sessionStorage.removeItem(DEMO_KEY)
    localStorage.removeItem('sf_user')
  }

  const login = useCallback(async (credentials) => {
    const data = await api.login(credentials)
    clearDemo()
    setUser(data.user)
    setStatus('authenticated')
    return data.user
  }, [])

  const register = useCallback(async (payload) => {
    const data = await api.register(payload)
    clearDemo()
    setUser(data.user)
    setStatus('authenticated')
    return data.user
  }, [])

  const enterDemo = useCallback(() => {
    if (typeof sessionStorage !== 'undefined') sessionStorage.setItem(DEMO_KEY, '1')
    localStorage.removeItem('sf_user')
    setUser(defaultUser)
    setStatus('demo')
  }, [])

  // Un 401 en cualquier petición personal significa que la cookie ya no es
  // válida. Se cierra la sesión local para que las rutas protegidas devuelvan
  // al login, en lugar de mantener una interfaz autenticada sin permisos.
  const expireSession = useCallback(() => {
    if (typeof sessionStorage !== 'undefined') sessionStorage.removeItem(DEMO_KEY)
    localStorage.removeItem('sf_user')
    setUser(null)
    setStatus('guest')
  }, [])

  useEffect(() => {
    if (typeof window === 'undefined') return undefined
    const handler = () => expireSession()
    window.addEventListener('sf:unauthorized', handler)
    return () => window.removeEventListener('sf:unauthorized', handler)
  }, [expireSession])

  const logout = useCallback(async () => {
    try {
      if (status === 'authenticated') await api.logout()
    } catch (error) {
      if (error?.status !== 401) console.warn('No se pudo cerrar la sesión remota:', error.message)
    } finally {
      clearDemo()
      setUser(null)
      setStatus('guest')
    }
  }, [status])

  const updateProfile = useCallback(async (payload) => {
    const data = await api.updateProfile(payload)
    setUser(data.user)
    return data.user
  }, [])

  const value = useMemo(() => ({
    status,
    user,
    login,
    register,
    logout,
    enterDemo,
    expireSession,
    updateProfile
  }), [status, user, login, register, logout, enterDemo, expireSession, updateProfile])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext) ?? DEFAULT_AUTH
}
