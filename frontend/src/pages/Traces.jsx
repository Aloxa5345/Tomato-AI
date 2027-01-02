import React, { useEffect, useState, useCallback, useRef } from 'react'
import { gw, cp } from '../api'
import { MOCK_TRACES, MOCK_TEAMS } from '../mock'
import { usePolling } from '../usePolling'
import { useLiveTraces } from '../useLiveTraces'

const INTERVAL = 5_000   // polling fallback interval

const providerChip = p => {
  if (!p) return <span className="chip c-gray">—</span>
  if (p === 'cache')     return <span className="chip c-cyan">⚡ cache</span>
  if (p === 'openai')    return <span className="chip c-purple">openai</span>
  if (p === 'anthropic') return <span className="chip c-gold">anthropic</span>
  return <span className="chip c-dark">{p}</span>
}

const latColor = ms =>
  !ms ? 'var(--tx3)' : ms < 150 ? 'var(--green)' : ms < 400 ? 'var(--gold)' : 'var(--red)'

/* ── Live Activity Feed (last 8 SSE events) ── */
function ActivityFeed({ events }) {
  if (!events.length) return null
  return (
    <div className="card mb3">
      <div className="card-h">
        <span style={{ display:'flex', alignItems:'center', gap:8 }}>
          <span style={{ width:7, height:7, borderRadius:'50%', display:'inline-block',
            background:'var(--green)', boxShadow:'0 0 6px var(--green)',
            animation:'blink 1.4s infinite' }} />
          Live Activity
        </span>
        <span style={{ fontSize:11, fontWeight:400, color:'var(--tx3)' }}>
          pushed from gateway via SSE
        </span>
      </div>
      <div style={{ display:'flex', flexDirection:'column', gap:0 }}>
        {events.map((e, i) => (
          <div key={e._id} style={{
            display:'flex', alignItems:'center', gap:12,
            padding:'8px 16px',
            borderBottom: i < events.length - 1 ? '1px solid rgba(255,255,255,.04)' : 'none',
            fontSize:12,
            opacity: 1 - i * 0.1,
            transition:'opacity .3s',
          }}>
            <span style={{ color:'var(--tx3)', fontSize:11, minWidth:60 }}>
              {new Date().toLocaleTimeString()}
            </span>
            {providerChip(e.provider)}
            <span style={{ color:'var(--tx2)', flex:1, overflow:'hidden',
              textOverflow:'ellipsis', whiteSpace:'nowrap' }}>
              {e.model || '—'}
            </span>
            <span style={{ color: latColor(e.latency_ms), fontWeight:600, minWidth:56, textAlign:'right' }}>
              {e.latency_ms != null ? `${e.latency_ms}ms` : '—'}
            </span>
            <span style={{ color:'var(--gold)', minWidth:70, textAlign:'right', fontFamily:'monospace' }}>
              ₹{parseFloat(e.cost_inr || 0).toFixed(5)}
            </span>
            <span className={`chip ${e.status === 'success' ? 'c-green' : 'c-red'}`} style={{ minWidth:60 }}>
              {e.status}
            </span>
            {e.cache_hit && <span className="chip c-cyan" style={{ fontSize:9 }}>CACHE</span>}
          </div>
        ))}
      </div>
    </div>
  )
}

export default function Traces() {
  const [traces,     setTraces]     = useState([])
  const [teams,      setTeams]      = useState([])
  const [filter,     setFilter]     = useState('')
  const [provider,   setProvider]   = useState('')
  const [status,     setStatus]     = useState('')
  const [limit,      setLimit]      = useState(100)
  const [loading,    setLoading]    = useState(false)
  const [expanded,   setExpanded]   = useState(null)
  const [isMock,     setIsMock]     = useState(false)
  const [lastAt,     setLastAt]     = useState(null)
  const [pulse,      setPulse]      = useState(false)
  const [liveEvents, setLiveEvents] = useState([])   // SSE feed (last 8)
  const liveSeqRef                  = useRef(0)
  const prevCountRef = useRef(0)

  /* ── SSE live feed ── */
  const onLiveTrace = useCallback((trace) => {
    const entry = { ...trace, _id: liveSeqRef.current++ }
    setLiveEvents(prev => [entry, ...prev].slice(0, 8))
    // Flash the pulse dot
    setPulse(true)
    setTimeout(() => setPulse(false), 600)
    // Also prepend to the main trace list if it matches current filters
    setTraces(prev => {
      const filtered = prev.filter(t => t.request_id !== trace.request_id)
      return [{ ...trace, id: trace.request_id, created_at: new Date().toISOString() },
              ...filtered].slice(0, limit)
    })
  }, [limit])

  const { connected: sseConnected } = useLiveTraces(onLiveTrace, !isMock)

  /* ── Load teams for name lookup ── */
  useEffect(() => {
    cp.get('/teams')
      .then(r => setTeams(r.data.teams || []))
      .catch(() => setTeams(MOCK_TEAMS.teams))
  }, [])

  /* ── Resolve filter: name → UUID if needed ── */
  const resolveTeamId = useCallback((raw) => {
    if (!raw) return ''
    // Already a UUID pattern
    if (/^[0-9a-f-]{36}$/i.test(raw)) return raw
    // Try to find by name
    const match = teams.find(t => t.name.toLowerCase() === raw.toLowerCase())
    return match ? match.id : raw
  }, [teams])

  /* ── Load traces ── */
  const load = useCallback(() => {
    setLoading(true)
    const teamId = resolveTeamId(filter)
    const params = new URLSearchParams({ limit: String(limit) })
    if (teamId)  params.set('team_id', teamId)

    gw.get(`/api/traces?${params}`)
      .then(r => {
        let rows = r.data.traces || []
        // Client-side filter by provider and status (backend doesn't support these yet)
        if (provider) rows = rows.filter(t => t.provider === provider)
        if (status)   rows = rows.filter(t => t.status   === status)
        // flash the activity pulse if new traces arrived
        if (rows.length > prevCountRef.current) {
          setPulse(true)
          setTimeout(() => setPulse(false), 600)
        }
        prevCountRef.current = rows.length
        setTraces(rows)
        setIsMock(false)
        setLastAt(Date.now())
      })
      .catch(() => {
        let rows = MOCK_TRACES.traces
        if (provider) rows = rows.filter(t => t.provider === provider)
        if (status)   rows = rows.filter(t => t.status   === status)
        setTraces(rows)
        setIsMock(true)
        setLastAt(Date.now())
      })
      .finally(() => setLoading(false))
  }, [filter, provider, status, limit, resolveTeamId])

  useEffect(() => { load() }, [load])

  usePolling(load, INTERVAL)

  /* ── Computed stats ── */
  const cacheHits   = traces.filter(t => t.cache_hit).length
  const errors      = traces.filter(t => t.status === 'error').length
  const avgLatency  = traces.length
    ? Math.round(traces.reduce((s, t) => s + (t.latency_ms || 0), 0) / traces.length)
    : 0
  const totalCost   = traces.reduce((s, t) => s + parseFloat(t.cost_inr || 0), 0)

  /* ── p50 / p95 latency ── */
  const sortedLat = [...traces]
    .map(t => t.latency_ms || 0)
    .filter(Boolean)
    .sort((a, b) => a - b)
  const p50 = sortedLat.length ? sortedLat[Math.floor(sortedLat.length * 0.50)] : null
  const p95 = sortedLat.length ? sortedLat[Math.floor(sortedLat.length * 0.95)] : null

  const toggle = id => setExpanded(e => e === id ? null : id)

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Request Traces</div>
          <div className="ph-sub">Every request through the gateway · click row to expand</div>
        </div>
        <div className="row">
          {isMock && <span className="demo-pill">Demo data</span>}
          <span style={{ display:'inline-flex', alignItems:'center', gap:5,
            fontSize:11, color:'var(--tx3)' }}>
            <span style={{ width:7, height:7, borderRadius:'50%', display:'inline-block',
              background: sseConnected ? 'var(--green)' : pulse ? 'var(--gold)' : 'var(--tx3)',
              boxShadow: sseConnected ? '0 0 6px var(--green)' : 'none',
              transition:'background .2s, box-shadow .2s' }} />
            {sseConnected ? 'SSE live' : 'polling 5 s'}
          </span>
          {lastAt && (
            <span style={{ fontSize:11, color:'var(--tx3)' }}>
              {Math.round((Date.now() - lastAt) / 1000)}s ago
            </span>
          )}
          <span style={{ fontSize: 12, color: 'var(--tx3)' }}>{traces.length} traces</span>
        </div>
      </div>

      <div className="pb">

        {/* ── Live activity feed (SSE) ── */}
        <ActivityFeed events={liveEvents} />

        {/* ── Summary stats bar ── */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(6, 1fr)', gap: 10, marginBottom: 18 }}>
          {[
            { label: 'Traces',    val: traces.length,                   color: 'var(--tx1)' },
            { label: 'p50 lat',   val: p50 ? `${p50}ms` : '—',         color: latColor(p50) },
            { label: 'p95 lat',   val: p95 ? `${p95}ms` : '—',         color: latColor(p95) },
            { label: 'Avg lat',   val: avgLatency ? `${avgLatency}ms` : '—', color: latColor(avgLatency) },
            { label: 'Cache hits',val: `${cacheHits}/${traces.length}`, color: 'var(--cyan)' },
            { label: 'Errors',    val: errors,                          color: errors ? 'var(--red)' : 'var(--green)' },
          ].map(s => (
            <div key={s.label} style={{
              padding: '10px 13px', borderRadius: 10,
              background: 'var(--glass)', border: '1px solid var(--border)',
            }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: 'var(--tx3)',
                letterSpacing: '.08em', marginBottom: 4 }}>{s.label.toUpperCase()}</div>
              <div style={{ fontSize: 18, fontWeight: 800, color: s.color }}>{s.val}</div>
            </div>
          ))}
        </div>

        {/* ── Filter bar ── */}
        <div className="row mb3" style={{ flexWrap: 'wrap', gap: 8 }}>
          <input className="inp" style={{ maxWidth: 220 }}
            placeholder="Filter by team name or ID…"
            value={filter}
            onChange={e => setFilter(e.target.value)} />

          <select className="sel" style={{ maxWidth: 160 }}
            value={provider} onChange={e => setProvider(e.target.value)}>
            <option value="">All providers</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="cache">Cache</option>
          </select>

          <select className="sel" style={{ maxWidth: 140 }}
            value={status} onChange={e => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            <option value="success">Success</option>
            <option value="error">Error</option>
          </select>

          <select className="sel" style={{ maxWidth: 120 }}
            value={limit} onChange={e => setLimit(Number(e.target.value))}>
            <option value={50}>50 rows</option>
            <option value={100}>100 rows</option>
            <option value={250}>250 rows</option>
            <option value={500}>500 rows</option>
          </select>

          <button className="btn btn-red btn-sm" onClick={load}>
            {loading ? <span className="spin" /> : '↻'} Load
          </button>

          <button className="btn btn-ghost btn-sm"
            onClick={() => { setFilter(''); setProvider(''); setStatus('') }}>
            Clear
          </button>
        </div>

        {/* ── Trace table ── */}
        <div className="card">
          <div className="card-b-p0" style={{ overflowX: 'auto' }}>
            <table className="tbl" style={{ fontSize: '12.5px', whiteSpace: 'nowrap' }}>
              <thead>
                <tr>
                  <th style={{ width: 28 }}></th>
                  <th>Time</th>
                  <th>Provider</th>
                  <th>Model</th>
                  <th>Latency</th>
                  <th>p50 / p95</th>
                  <th>Tokens</th>
                  <th>Cost ₹</th>
                  <th>Cache</th>
                  <th>Fallback</th>
                  <th>Policy</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {traces.length === 0 && !loading && (
                  <tr>
                    <td colSpan={12} style={{ textAlign: 'center', color: 'var(--tx3)', padding: '36px' }}>
                      No traces yet — make requests through the gateway
                    </td>
                  </tr>
                )}
                {traces.map(t => (
                  <React.Fragment key={t.id}>
                    <tr onClick={() => toggle(t.id)} style={{ cursor: 'pointer' }}>
                      <td style={{ color: 'var(--tx3)', textAlign: 'center' }}>
                        {expanded === t.id ? '▾' : '▸'}
                      </td>
                      <td style={{ color: 'var(--tx2)' }}>
                        {new Date(t.created_at).toLocaleTimeString()}
                      </td>
                      <td>{providerChip(t.provider)}</td>
                      <td style={{ color: 'var(--tx2)', maxWidth: 160,
                        overflow: 'hidden', textOverflow: 'ellipsis' }}>
                        {t.model || '—'}
                      </td>
                      <td>
                        <span style={{ fontWeight: 600, color: latColor(t.latency_ms) }}>
                          {t.latency_ms != null ? `${t.latency_ms}ms` : '—'}
                        </span>
                      </td>
                      <td style={{ color: 'var(--tx3)', fontSize: 11 }}>
                        {p50 ? `${p50}ms` : '—'} / {p95 ? `${p95}ms` : '—'}
                      </td>
                      <td>{(t.prompt_tokens || 0) + (t.completion_tokens || 0)}</td>
                      <td className="mono">₹{parseFloat(t.cost_inr || 0).toFixed(5)}</td>
                      <td>
                        {t.cache_hit
                          ? <span className="chip c-cyan">HIT</span>
                          : <span className="chip c-gray">MISS</span>}
                      </td>
                      <td>
                        {t.fallback_used
                          ? <span className="chip c-gold">YES</span>
                          : <span className="chip c-gray">NO</span>}
                      </td>
                      <td><span className="chip c-purple">{t.routing_policy || '—'}</span></td>
                      <td>
                        <span className={`chip ${t.status === 'success' ? 'c-green' : 'c-red'}`}>
                          {t.status}
                        </span>
                      </td>
                    </tr>

                    {/* Expanded detail row */}
                    {expanded === t.id && (
                      <tr className="detail-row">
                        <td colSpan={12}>
                          <div style={{
                            display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)',
                            gap: 16, padding: '14px 16px', fontSize: 12,
                          }}>
                            <div>
                              <div style={{ color: 'var(--tx3)', marginBottom: 4,
                                fontSize: 11, fontWeight: 700, letterSpacing: '.05em' }}>
                                REQUEST ID
                              </div>
                              <code style={{ fontSize: 10 }}>{t.request_id}</code>
                            </div>
                            <div>
                              <div style={{ color: 'var(--tx3)', marginBottom: 4,
                                fontSize: 11, fontWeight: 700, letterSpacing: '.05em' }}>
                                TEAM ID
                              </div>
                              <code style={{ fontSize: 10 }}>{t.team_id || '—'}</code>
                            </div>
                            <div>
                              <div style={{ color: 'var(--tx3)', marginBottom: 4,
                                fontSize: 11, fontWeight: 700, letterSpacing: '.05em' }}>
                                TOKENS
                              </div>
                              <span>
                                ↑ <strong>{t.prompt_tokens || 0}</strong> prompt ·{' '}
                                ↓ <strong>{t.completion_tokens || 0}</strong> completion
                              </span>
                            </div>
                            <div>
                              <div style={{ color: 'var(--tx3)', marginBottom: 4,
                                fontSize: 11, fontWeight: 700, letterSpacing: '.05em' }}>
                                LATENCY / COST
                              </div>
                              <span style={{ color: latColor(t.latency_ms) }}>
                                {t.latency_ms != null ? `${t.latency_ms}ms` : '—'}
                              </span>
                              {' · '}
                              <span style={{ color: 'var(--gold)' }}>
                                ₹{parseFloat(t.cost_inr || 0).toFixed(6)}
                              </span>
                            </div>
                            {t.error_message && (
                              <div style={{ gridColumn: '1/-1' }}>
                                <div style={{ color: 'var(--tx3)', marginBottom: 4,
                                  fontSize: 11, fontWeight: 700, letterSpacing: '.05em' }}>
                                  ERROR
                                </div>
                                <code style={{ color: '#ff7a85' }}>{t.error_message}</code>
                              </div>
                            )}
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>

          {/* Footer: total cost + spend */}
          {traces.length > 0 && (
            <div style={{
              padding: '10px 16px', borderTop: '1px solid var(--border)',
              display: 'flex', gap: 24, fontSize: 12, color: 'var(--tx2)',
            }}>
              <span>
                Total cost: <strong style={{ color: 'var(--gold)' }}>
                  ₹{totalCost.toFixed(5)}
                </strong>
              </span>
              <span>
                Cache hit rate: <strong style={{ color: 'var(--cyan)' }}>
                  {traces.length ? ((cacheHits / traces.length) * 100).toFixed(1) : 0}%
                </strong>
              </span>
              <span>
                Error rate: <strong style={{ color: errors ? 'var(--red)' : 'var(--green)' }}>
                  {traces.length ? ((errors / traces.length) * 100).toFixed(1) : 0}%
                </strong>
              </span>
            </div>
          )}
        </div>

      </div>
    </>
  )
}
