import React from 'react'
import { NavLink } from 'react-router-dom'
import { Activity, BarChart3, Bot, Dumbbell, Home, UserRound, ScanLine, Gauge } from 'lucide-react'
import Brand from './Brand'
import { useApp } from '../context/AppContext'

const nav = [
  ['/inicio', Home, 'Inicio'],
  ['/plan', Dumbbell, 'Mi Plan'],
  ['/coach', Bot, 'IA Coach'],
  ['/analisis', ScanLine, 'Análisis IA'],
  ['/progreso', BarChart3, 'Progreso'],
  ['/perfil', UserRound, 'Perfil']
]

export default function Sidebar() {
  const { dataMode } = useApp()
  return (
    <aside className="sidebar">
      <Brand />
      <div className="side-label">NAVEGACIÓN</div>
      <nav>
        {nav.map(([to, Icon, label]) => (
          <NavLink key={to} to={to} className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
            <Icon size={19}/><span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="load-card">
        <div className="load-row"><span>ESTADO DE CARGA{dataMode === 'demo' ? ' · DEMO' : ''}</span><b>Óptimo</b></div>
        <div className="load-track"><i style={{width:'88%'}}/></div>
        <small>Valor simulado; no es una medición clínica</small>
      </div>
    </aside>
  )
}
