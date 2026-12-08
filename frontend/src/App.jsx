import React from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import Brand from './components/Brand'
import Layout from './components/Layout'
import Login from './pages/Login'
import Onboarding from './pages/Onboarding'
import Dashboard from './pages/Dashboard'
import Plan from './pages/Plan'
import Workout from './pages/Workout'
import Coach from './pages/Coach'
import Technique from './pages/Technique'
import Progress from './pages/Progress'
import Profile from './pages/Profile'
import { useAuth } from './context/AuthContext'

function SessionLoading() {
  return (
    <div className="login-page">
      <div className="login-panel">
        <Brand />
        <p>Cargando tu sesión…</p>
      </div>
    </div>
  )
}

function ProtectedRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'loading') return <SessionLoading />
  if (status !== 'authenticated' && status !== 'demo') {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    )
  }
  return <Outlet />
}

function PublicOnly() {
  const { status } = useAuth()

  if (status === 'loading') return <SessionLoading />
  if (status === 'authenticated' || status === 'demo') {
    return <Navigate to="/inicio" replace />
  }
  return <Outlet />
}

export default function App() {
  return (
    <Routes>
      <Route element={<PublicOnly />}>
        <Route path="/login" element={<Login />} />
        <Route path="/registro" element={<Onboarding />} />
      </Route>
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/inicio" replace />} />
          <Route path="/inicio" element={<Dashboard />} />
          <Route path="/plan" element={<Plan />} />
          <Route path="/entrenamiento" element={<Workout />} />
          <Route path="/coach" element={<Coach />} />
          <Route path="/analisis" element={<Technique />} />
          <Route path="/progreso" element={<Progress />} />
          <Route path="/perfil" element={<Profile />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/inicio" replace />} />
    </Routes>
  )
}
