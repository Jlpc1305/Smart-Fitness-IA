import React from 'react'
import { Dumbbell } from 'lucide-react'

export default function Brand({ compact = false }) {
  return (
    <div className="brand">
      <div className="brand-mark"><Dumbbell size={compact ? 18 : 22} /></div>
      {!compact && <div><strong>Smart Fitness AI</strong><small>PLATAFORMA ÉLITE</small></div>}
    </div>
  )
}
