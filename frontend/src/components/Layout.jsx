import React from 'react'
import { Outlet } from 'react-router-dom'
import Sidebar from './Sidebar'
import Topbar from './Topbar'
import { DemoNotice } from './UI'
import { useApp } from '../context/AppContext'

export default function Layout() {
  const { dataMode, dataModeReason } = useApp()
  return (
    <div className="app-shell">
      <Sidebar />
      <div className="app-main">
        <Topbar />
        <main className="content">
          {dataMode === 'demo' && <DemoNotice>{dataModeReason}</DemoNotice>}
          <Outlet />
        </main>
      </div>
    </div>
  )
}
