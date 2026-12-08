import React, { useState } from 'react'
import { ArrowLeft, ArrowRight, CheckCircle2, Dumbbell, ShieldAlert, ShieldCheck, Sparkles, UserRound } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import Brand from '../components/Brand'
import { useAuth } from '../context/AuthContext'
import { Button } from '../components/UI'

const steps = ['Cuenta','Perfil fitness','Objetivo y disponibilidad','Preferencias IA']
const numericFields = ['edad','estatura','peso_actual','frecuencia_semana','tiempo_sesion']
const initialForm = {
  nombre: '',
  email: '',
  password: '',
  edad: '',
  estatura: '',
  peso_actual: '',
  nivel_condicion: 'Principiante',
  objetivo_principal: 'Hipertrofia y Fuerza',
  frecuencia_semana: '',
  tiempo_sesion: '',
  equipamiento: 'Gimnasio comercial completo'
}

export default function Onboarding() {
  const { register } = useAuth()
  const nav = useNavigate()
  const [step,setStep]=useState(0)
  const [form,setForm]=useState(initialForm)
  const [notice,setNotice]=useState('')
  const [busy,setBusy]=useState(false)
  const [prefs,setPrefs]=useState({ carga: true, descanso: true, coach: true })
  const upd=(k,v)=>setForm(f=>({...f,[k]:v}))

  const next=()=>{
    if(step===0){
      if(!form.nombre.trim()||!form.email.trim()||!form.password.trim()){setNotice('Completa nombre, correo y contraseña para continuar.');return}
      if(!form.email.includes('@')){setNotice('Escribe un correo electrónico válido.');return}
      if(form.password.length<8){setNotice('La contraseña debe tener al menos 8 caracteres.');return}
    }
    setNotice('');setStep(step+1)
  }

  const finish=async()=>{
    if(numericFields.some(k=>{const n=Number(form[k]);return !Number.isFinite(n)||n<=0})){setNotice('Revisa edad, estatura, peso, frecuencia y tiempo: deben ser mayores que cero.');return}
    setNotice('');setBusy(true)
    try {
      await register({
        nombre: form.nombre.trim(),
        email: form.email.trim(),
        password: form.password,
        edad: Number(form.edad),
        estatura: Number(form.estatura),
        peso_actual: Number(form.peso_actual),
        nivel_condicion: form.nivel_condicion,
        objetivo_principal: form.objetivo_principal,
        frecuencia_semana: Number(form.frecuencia_semana),
        tiempo_sesion: Number(form.tiempo_sesion),
        equipamiento: form.equipamiento,
        preferencias_ia: { ...prefs },
        remember: true
      })
      nav('/inicio', { replace: true })
    } catch (error) {
      setNotice(error?.message || 'No se pudo crear la cuenta. Revisa los datos e inténtalo de nuevo.')
    } finally {
      setBusy(false)
    }
  }

  return <div className="onboard-page"><div className="onboard-shell"><Brand/>
    <div className="stepper">{steps.map((s,i)=><div key={s} className={`step ${i<=step?'done':''}`}><span>{i<step?<CheckCircle2 size={16}/>:i+1}</span><b>{s}</b></div>)}</div>
    <section className="onboard-card">
      <div className="onboard-head"><span className="round-icon"><Sparkles/></span><div><h1>{steps[step]}</h1><p>Completa la información necesaria para personalizar Smart Fitness AI.</p></div></div>
      {notice&&<div className="notice"><ShieldAlert size={16}/><span>{notice}</span></div>}
      {step===0 && <div className="form-grid"><Field label="Nombre" value={form.nombre} onChange={v=>upd('nombre',v)}/><Field label="Correo" value={form.email} onChange={v=>upd('email',v)}/><Field label="Contraseña" type="password" value={form.password} onChange={v=>upd('password',v)}/><small>La contraseña se envía a FastAPI y se guarda únicamente como hash Argon2id en PostgreSQL.</small></div>}
      {step===1 && <div className="form-grid four"><Field label="Edad" value={form.edad} onChange={v=>upd('edad',v)}/><Field label="Estatura (cm)" value={form.estatura} onChange={v=>upd('estatura',v)}/><Field label="Peso actual (kg)" value={form.peso_actual} onChange={v=>upd('peso_actual',v)}/><Select label="Nivel" value={form.nivel_condicion} onChange={v=>upd('nivel_condicion',v)} options={['Principiante','Intermedio','Avanzado']}/></div>}
      {step===2 && <div className="form-grid two"><Select label="Objetivo principal" value={form.objetivo_principal} onChange={v=>upd('objetivo_principal',v)} options={['Hipertrofia y Fuerza','Pérdida de grasa','Fuerza','Resistencia']}/><Field label="Frecuencia semanal" value={form.frecuencia_semana} onChange={v=>upd('frecuencia_semana',v)}/><Field label="Tiempo por sesión (min)" value={form.tiempo_sesion} onChange={v=>upd('tiempo_sesion',v)}/><Select label="Equipamiento" value={form.equipamiento} onChange={v=>upd('equipamiento',v)} options={['Gimnasio comercial completo','Casa con mancuernas','Peso corporal']}/></div>}
      {step===3 && <div className="preference-grid"><Pref icon={<Dumbbell/>} title="Ajustes de carga" text="Permitir recomendaciones sobre carga y progresión" checked={prefs.carga} onChange={v=>setPrefs(p=>({...p,carga:v}))}/><Pref icon={<ShieldCheck/>} title="Ajustes de descanso" text="Permitir recomendaciones sobre recuperación y descanso" checked={prefs.descanso} onChange={v=>setPrefs(p=>({...p,descanso:v}))}/><Pref icon={<UserRound/>} title="IA Coach activa" text="Usar contexto de perfil, rutina y progreso en el asistente" checked={prefs.coach} onChange={v=>setPrefs(p=>({...p,coach:v}))}/></div>}
      <div className="onboard-actions"><Button variant="ghost" onClick={()=>step?setStep(step-1):nav('/login')}><ArrowLeft size={16}/> Atrás</Button>{step<3?<Button onClick={next}>Continuar <ArrowRight size={16}/></Button>:<Button onClick={finish} disabled={busy}>{busy?'Creando cuenta…':'Crear cuenta y continuar'} <CheckCircle2 size={16}/></Button>}</div>
    </section>
  </div></div>
}
function Field({label,value,onChange,type='text'}){return <label className="control"><span>{label}</span><input type={type} value={value} onChange={e=>onChange(e.target.value)}/></label>}
function Select({label,value,onChange,options}){return <label className="control"><span>{label}</span><select value={value} onChange={e=>onChange(e.target.value)}>{options.map(o=><option key={o}>{o}</option>)}</select></label>}
function Pref({icon,title,text,checked,onChange}){return <label className="pref-card"><input type="checkbox" checked={checked} onChange={e=>onChange(e.target.checked)}/><span className="pref-icon">{icon}</span><div><b>{title}</b><small>{text}</small></div></label>}
