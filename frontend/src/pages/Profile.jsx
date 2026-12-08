import React, { useState } from 'react'
import { BrainCircuit, CheckCircle2, Dumbbell, Save, ShieldAlert, Sparkles, UserRound } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Badge, Button, Card } from '../components/UI'
import { useApp } from '../context/AppContext'
import { useAuth } from '../context/AuthContext'

const numericFields = ['edad', 'estatura', 'peso_actual', 'frecuencia_semana', 'tiempo_sesion']
const initials = (name = '') => name.split(' ').filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase() || 'SF'

export default function Profile(){
 const {user,setUser,routine,dataMode}=useApp(); const {updateProfile}=useAuth(); const nav=useNavigate()
 const [form,setForm]=useState({...user}); const [saved,setSaved]=useState(false); const [saving,setSaving]=useState(false); const [notice,setNotice]=useState(null)
 const upd=(k,v)=>setForm(f=>({...f,[k]:v}))
 const save=async()=>{
   const invalid=numericFields.some(k=>{const n=Number(form[k]);return !Number.isFinite(n)||n<=0})
   if(invalid){setNotice({tone:'error',text:'Revisa los campos numéricos: deben ser mayores que cero.'});return false}
   const next={...form,edad:+form.edad,estatura:+form.estatura,peso_actual:+form.peso_actual,frecuencia_semana:+form.frecuencia_semana,tiempo_sesion:+form.tiempo_sesion}
   setSaving(true)
   try {
     if(dataMode==='real'){
       const updated=await updateProfile({
         nombre:next.nombre,
         edad:next.edad,
         estatura:next.estatura,
         peso_actual:next.peso_actual,
         nivel_condicion:next.nivel_condicion,
         objetivo_principal:next.objetivo_principal,
         frecuencia_semana:next.frecuencia_semana,
         tiempo_sesion:next.tiempo_sesion,
         equipamiento:next.equipamiento,
         preferencias_ia:next.preferencias_ia
       })
       setUser(updated);setForm({...updated});setSaved(true);setNotice({tone:'ok',text:'Perfil guardado en PostgreSQL.'})
     } else {
       setUser(next);setForm(next);setSaved(true);setNotice({tone:'ok',text:'Perfil guardado en este navegador (modo demo).'})
     }
     setTimeout(()=>setSaved(false),1800)
     return true
   } catch(error) {
     setNotice({tone:'error',text:error?.message||'No se pudo guardar el perfil.'})
     return false
   } finally {
     setSaving(false)
   }
 }
 const reset=()=>{setForm({...user});setSaved(false);setNotice({tone:'ok',text:'Cambios sin guardar descartados.'})}
 const saveAndUpdate=async()=>{if(await save())nav('/plan?generar=1')}
 return <div className="page"><div className="profile-hero"><div className="profile-avatar">{initials(user.nombre)}</div><div><Badge>PLAN ACTIVO</Badge><h1>Perfil de Usuario y Objetivos</h1><p>Configura los datos biométricos, objetivos y disponibilidad que utiliza Smart Fitness AI.</p><div className="profile-tags"><Badge>{user.objetivo_principal}</Badge><Badge tone="cyan">{user.nivel_condicion}</Badge></div></div><div className="profile-actions"><Button variant="ghost" onClick={reset}>Descartar cambios</Button><Button onClick={save} disabled={saving}><Save size={17}/> {saving?'Guardando…':saved?'Guardado':'Guardar cambios'}</Button></div></div>
 {notice&&<div className="notice">{notice.tone==='error'?<ShieldAlert size={16}/>:<CheckCircle2 size={16}/>}<span>{notice.text}</span></div>}
 <Card className="profile-tabs"><span className="active">Datos biométricos</span><span>Definición de objetivos</span><span>Preferencias de IA</span></Card>
 <div className="profile-grid"><Card><h3><UserRound/>Datos físicos</h3><div className="form-grid four"><Field label="Edad" value={form.edad} onChange={v=>upd('edad',v)}/><Field label="Estatura (cm)" value={form.estatura} onChange={v=>upd('estatura',v)}/><Field label="Peso actual (kg)" value={form.peso_actual} onChange={v=>upd('peso_actual',v)}/><Select label="Nivel" value={form.nivel_condicion} onChange={v=>upd('nivel_condicion',v)} options={['Principiante','Intermedio','Avanzado']}/></div></Card><Card><h3><Dumbbell/>Objetivo y disponibilidad</h3><div className="form-grid four"><Select label="Objetivo" value={form.objetivo_principal} onChange={v=>upd('objetivo_principal',v)} options={['Hipertrofia y Fuerza','Fuerza','Pérdida de grasa','Resistencia']}/><Field label="Días por semana" value={form.frecuencia_semana} onChange={v=>upd('frecuencia_semana',v)}/><Field label="Tiempo sesión" value={form.tiempo_sesion} onChange={v=>upd('tiempo_sesion',v)}/><Field label="Equipamiento" value={form.equipamiento} onChange={v=>upd('equipamiento',v)}/></div></Card></div>
 <Card className="profile-ai"><span className="round-icon"><BrainCircuit/></span><div><h3>¿Lista para sincronizar tu progreso?</h3><p>Guarda el perfil y solicita una nueva propuesta de rutina. El resultado dependerá de si Gemini está configurado; si no, se conserva la rutina actual. Versión actual: {routine.version}.</p></div><Button variant="ai" onClick={saveAndUpdate} disabled={saving}><Sparkles size={17}/> Guardar y solicitar actualización con IA</Button></Card>
 </div>
}
function Field({label,value,onChange}){return <label className="control"><span>{label}</span><input value={value} onChange={e=>onChange(e.target.value)}/></label>}
function Select({label,value,onChange,options}){return <label className="control"><span>{label}</span><select value={value} onChange={e=>onChange(e.target.value)}>{options.map(o=><option key={o}>{o}</option>)}</select></label>}
