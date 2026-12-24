import React, { useState, useEffect } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import Teams     from './pages/Teams'
import Traces    from './pages/Traces'
import Prompts   from './pages/Prompts'
import Evals     from './pages/Evals'
import Agent     from './pages/Agent'
import { gw }   from './api'

const NAV = [
  { section: 'OVERVIEW' },
  { to: '/',        icon: '◈', label: 'Dashboard', end: true },
  { to: '/traces',  icon: '◎', label: 'Traces', pill: 'LIVE' },
  { section: 'CONFIGURE' },
  { to: '/teams',   icon: '⬡', label: 'Teams' },
  { to: '/prompts', icon: '⟡', label: 'Prompts' },
  { to: '/evals',   icon: '⊞', label: 'Evals' },
  { section: 'REFERENCE' },
  { to: '/agent',   icon: '⟢', label: 'Refund Agent' },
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
          {/* Logo */}
          <div className="sb-logo">
            <div className="sb-logo-row">
              <div className="sb-icon">🍅</div>
              <div>
                <div className="sb-brand">Tomato AI</div>
                <div className="sb-tagline">LLM Gateway Platform</div>
              </div>
            </div>
          </div>

          {/* Gateway status */}
          <div className="sb-status">
            <span className={`dot ${online === null ? 'dot-gray' : online ? 'dot-green' : 'dot-red'}`} />
            <span style={{ fontSize: 12, color: 'var(--tx2)' }}>
              {online === null ? 'Connecting…' : online ? 'Gateway online' : 'Gateway offline'}
            </span>
          </div>

          {/* Nav links */}
          <nav className="sb-nav">
            {NAV.map((n, i) =>
              n.section
                ? <div key={i} className="nav-label">{n.section}</div>
                : (
                  <NavLink key={n.to} to={n.to} end={n.end}
                    className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}>
                    <span className="ni">{n.icon}</span>
                    <span>{n.label}</span>
                    {n.pill && <span className="nav-pill">{n.pill}</span>}
                  </NavLink>
                )
            )}
          </nav>

          <div className="sb-foot">
            <div>Round 2 · AI Engineer Challenge</div>
            <div>M1–M8 · 100 pts · v1.0.0</div>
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
