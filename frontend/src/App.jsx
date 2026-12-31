import React, { useState, useEffect } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import Teams     from './pages/Teams'
import Traces    from './pages/Traces'
import Prompts   from './pages/Prompts'
import Evals     from './pages/Evals'
import Agent     from './pages/Agent'
import { gw }   from './api'

/* ── Icon set (16px stroke icons, Feather-style) ── */
const paths = {
  grid:    'M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z',
  pulse:   'M3 12h4l3-8 4 16 3-8h4',
  users:   'M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
  layers:  'M12 2 2 7l10 5 10-5zM2 17l10 5 10-5M2 12l10 5 10-5',
  beaker:  'M9 2v6l-5 9a3 3 0 0 0 2.6 4.5h10.8A3 3 0 0 0 20 17l-5-9V2M8 2h8M7.5 13h9',
  bot:     'M9 10h.01M15 10h.01M5 6h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2zM12 6V3M8 15h8',
}
const Icon = ({ d }) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
       strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
    <path d={d} />
  </svg>
)

const Logo = () => (
  <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <circle cx="12" cy="13.5" r="8" fill="#e5484d" opacity=".9"/>
    <path d="M12 5.5c-1.4-1.2-3.4-1.4-4.6-.6 1.1.9 2.2 1.3 3.4 1.2"
          fill="#3fb373"/>
    <path d="M12 5.5c1.4-1.2 3.4-1.4 4.6-.6-1.1.9-2.2 1.3-3.4 1.2"
          fill="#3fb373"/>
    <path d="M12 6.1c0-1.4.6-2.6 1.6-3.3" stroke="#3fb373"
          strokeWidth="1.6" strokeLinecap="round"/>
    <path d="M9 12.2c1-1 2.4-1 3.2 0M8 15.4c1.6 1.3 6.4 1.3 8 0"
          stroke="#0a0b0f" strokeWidth="1.4" strokeLinecap="round" opacity=".55"/>
  </svg>
)

const NAV = [
  { section: 'Overview' },
  { to: '/',        icon: 'grid',   label: 'Dashboard', end: true },
  { to: '/traces',  icon: 'pulse',  label: 'Traces' },
  { section: 'Configure' },
  { to: '/teams',   icon: 'users',  label: 'Teams' },
  { to: '/prompts', icon: 'layers', label: 'Prompts' },
  { to: '/evals',   icon: 'beaker', label: 'Evals' },
  { section: 'Reference app' },
  { to: '/agent',   icon: 'bot',    label: 'Refund Agent' },
]

export default function App() {
  const [online, setOnline] = useState(null)

  useEffect(() => {
    const ping = () => gw.get('/api/health').then(() => setOnline(true)).catch(() => setOnline(false))
    ping()
    const id = setInterval(ping, 15000)
    return () => clearInterval(id)
  }, [])

  return (
    <BrowserRouter>
      <div className="mesh" />
      <div className="shell">

        {/* ── Sidebar ── */}
        <aside className="sb">
          <div className="sb-logo">
            <div className="sb-logo-row">
              <div className="sb-icon"><Logo /></div>
              <div>
                <div className="sb-brand">Tomato AI</div>
                <div className="sb-tagline">Gateway Console</div>
              </div>
            </div>
          </div>

          <div className="sb-status">
            <span className={`dot ${online === null ? 'dot-gray' : online ? 'dot-green' : 'dot-red'}`} />
            <span>
              {online === null ? 'Connecting…' : online ? 'Gateway online' : 'Gateway offline'}
            </span>
          </div>

          <nav className="sb-nav">
            {NAV.map((n, i) =>
              n.section
                ? <div key={i} className="nav-label">{n.section}</div>
                : (
                  <NavLink key={n.to} to={n.to} end={n.end}
                    className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}>
                    <span className="ni"><Icon d={paths[n.icon]} /></span>
                    <span>{n.label}</span>
                    {n.pill && <span className="nav-pill">{n.pill}</span>}
                  </NavLink>
                )
            )}
          </nav>

          <div className="sb-foot">
            <div>Tomato AI · v1.0</div>
            <div>Routing · Budgets · Guardrails</div>
          </div>
        </aside>

        {/* ── Main ── */}
        <main className="main">
          <Routes>
            <Route path="/"        element={<Dashboard />} />
            <Route path="/traces"  element={<Traces />} />
            <Route path="/teams"   element={<Teams />} />
            <Route path="/prompts" element={<Prompts />} />
            <Route path="/evals"   element={<Evals />} />
            <Route path="/agent"   element={<Agent />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
