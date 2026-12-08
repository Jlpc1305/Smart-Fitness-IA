import React from 'react'

export function Card({ children, className = '' }) { return <section className={`glass-card ${className}`}>{children}</section> }
export function Badge({ children, tone='primary' }) { return <span className={`badge badge-${tone}`}>{children}</span> }
export function Button({ children, variant='primary', className='', type='button', ...props }) {
  return <button type={type} className={`btn btn-${variant} ${className}`} {...props}>{children}</button>
}
export function DemoNotice({ children }) {
  return (
    <div className="notice" role="status">
      <Badge>MODO DEMO</Badge>
      <span>{children}</span>
    </div>
  )
}
export function Metric({ label, value, suffix, hint, tone='primary' }) {
  return <Card className="metric-card"><div className="metric-label">{label}</div><div className={`metric-value tone-${tone}`}>{value}{suffix && <span>{suffix}</span>}</div>{hint && <div className="metric-hint">{hint}</div>}</Card>
}
