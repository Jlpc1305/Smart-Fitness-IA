import React, { useState } from 'react'
import { AtSign, BrainCircuit, Check, Dumbbell, Eye, EyeOff, LockKeyhole, ShieldAlert, Sparkles, TrendingUp, UserPlus } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import Brand from '../components/Brand'
import { Button } from '../components/UI'
import { useAuth } from '../context/AuthContext'

export default function Login() {
  const nav = useNavigate()
  const location = useLocation()
  const { login, enterDemo } = useAuth()
  const [show, setShow] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    if (!email.trim() || !password) {
      setError('Escribe un correo y una contraseña para continuar.')
      return
    }
    setError('')
    setBusy(true)
    try {
      await login({ email: email.trim(), password, remember })
      nav(location.state?.from || '/inicio', { replace: true })
    } catch (loginError) {
      setError(loginError?.message || 'No se pudo iniciar sesión. Inténtalo de nuevo.')
    } finally {
      setBusy(false)
    }
  }

  const startDemo = () => {
    enterDemo()
    nav('/inicio', { replace: true })
  }

  return <div className="login-page">
    <div className="login-glow glow-a"/><div className="login-glow glow-b"/>
    <div className="login-grid">
      <section className="login-story">
        <div><span className="badge badge-primary"><Sparkles size={14}/> PLATAFORMA INTELIGENTE</span>
          <h1>Entrenamiento inteligente adaptado a tus metas</h1>
          <p>Smart Fitness AI analiza tu perfil, disponibilidad, nivel e historial para generar planes de entrenamiento y recomendaciones con asistencia de IA.</p>
          <div className="feature-stack">
            <div><span><Dumbbell/></span><b>Planes adaptativos</b><small>Rutinas personalizadas según tu objetivo y disponibilidad.</small></div>
            <div><span><BrainCircuit/></span><b>Coach con IA</b><small>Recomendaciones explicables usando tu contexto real.</small></div>
            <div><span><TrendingUp/></span><b>Seguimiento de progreso</b><small>Analiza cargas, cumplimiento y evolución de entrenamiento.</small></div>
          </div>
        </div>
        <small className="story-foot">SMART FITNESS AI · PROTOTIPO ACADÉMICO DE INTEGRACIÓN DE IA</small>
      </section>
      <section className="login-panel">
        <Brand/>
        <div className="notice"><ShieldAlert size={16}/><span><b>Acceso real:</b> tu contraseña se verifica con Argon2id y la sesión se guarda en una cookie HttpOnly. No se guardan tokens en localStorage.</span></div>
        <form onSubmit={submit} className="login-form">
          <label>Correo electrónico</label>
          <div className="field"><AtSign size={18}/><input value={email} onChange={(event) => setEmail(event.target.value)} type="email" autoComplete="email" aria-label="Correo electrónico" required/><Check size={17} className="field-ok"/></div>
          <div className="form-row"><label>Contraseña</label><button type="button" className="link-btn" disabled title="La recuperación de contraseña todavía no está implementada">¿Olvidaste tu contraseña?</button></div>
          <div className="field"><LockKeyhole size={18}/><input value={password} onChange={(event) => setPassword(event.target.value)} type={show ? 'text' : 'password'} autoComplete="current-password" aria-label="Contraseña" required/><button type="button" className="field-action" aria-label={show ? 'Ocultar contraseña' : 'Mostrar contraseña'} onClick={() => setShow(!show)}>{show ? <EyeOff size={18}/> : <Eye size={18}/>}</button></div>
          {error && <small className="notice"><ShieldAlert size={15}/><span>{error}</span></small>}
          <label className="check-row"><input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)}/> Recordar sesión en este dispositivo</label>
          <button className="login-submit" disabled={busy}>{busy ? 'Iniciando sesión…' : 'Iniciar sesión'}</button>
        </form>
        <div className="login-register">¿No tienes una cuenta? <Link to="/registro"><UserPlus size={14}/> Regístrate aquí</Link></div>
        <div className="login-demo-row">
          <span>¿Solo quieres explorar?</span>
          <Button variant="ghost" onClick={startDemo}>Entrar en modo demostración</Button>
        </div>
        <small className="login-note">Modo demo separado: no valida credenciales ni crea una sesión autenticada.</small>
      </section>
    </div>
  </div>
}
