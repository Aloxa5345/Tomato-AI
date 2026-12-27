import React, { useEffect, useState, useCallback } from 'react'
import {
  AreaChart, Area, BarChart, Bar,
  XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell,
} from 'recharts'
import { gw, cp } from '../api'
import { MOCK_DASHBOARD, MOCK_PROVIDERS, MOCK_TEAMS, MOCK_CACHE } from '../mock'

const PAL = ['#ff3d4a','#00d4ff','#a78bfa','#fbbf24','#34d399']

const spark = (seed, n=10) =>
  Array.from({length:n},(_,i)=>({ v: 20 + Math.abs(Math.sin(seed+i*1.4))*65 }))

const Tip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null
  return (
    <div style={{background:'#0c0f1a',border:'1px solid rgba(255,255,255,.1)',
      borderRadius:9,padding:'9px 13px',fontSize:12}}>
      <div style={{color:'var(--tx3)',marginBottom:4}}>{label}</div>
      {payload.map(p=>(
        <div key={p.name} style={{color:p.color||'var(--tx1)',fontWeight:600}}>
          {p.name}: {typeof p.value==='number'
            ? (p.name.includes('₹') ? `₹${p.value.toFixed(4)}` : p.value)
            : p.value}
        </div>
      ))}
    </div>
  )
}

/* ── Reusable progress bar ─────────────────────────────────── */
function ProgressBar({ value, max, color, label, fmt }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0
  const c = color || (pct > 90 ? 'var(--red)' : pct > 70 ? 'var(--gold)' : 'var(--green)')
  return (
    <div style={{minWidth:110}}>
      {label && (
        <div style={{display:'flex',justifyContent:'space-between',
          fontSize:10.5,marginBottom:3,color:'var(--tx3)'}}>
          <span>{label}</span>
          <span style={{color:c,fontWeight:600}}>{pct.toFixed(0)}%</span>
        </div>
      )}
      <div className="lat-bar">
        <div style={{height:'100%',borderRadius:2,background:c,
          width:`${pct}%`,transition:'width .4s'}}/>
      </div>
      {fmt && (
        <div style={{fontSize:10,color:'var(--tx3)',marginTop:2}}>{fmt}</div>
      )}
    </div>
  )
}

/* ── Cache hit rate ring ────────────────────────────────────── */
function CacheRing({ rate, size=56 }) {
  const r = (size - 8) / 2
  const circ = 2 * Math.PI * r
  const pct  = Math.min(1, rate || 0)
  const color = pct > 0.5 ? 'var(--green)' : pct > 0.2 ? 'var(--gold)' : 'var(--tx3)'
  return (
    <svg width={size} height={size} style={{transform:'rotate(-90deg)'}}>
      <circle cx={size/2} cy={size/2} r={r}
        fill="none" stroke="rgba(255,255,255,.07)" strokeWidth={6}/>
      <circle cx={size/2} cy={size/2} r={r}
        fill="none" stroke={color} strokeWidth={6}
        strokeDasharray={circ}
        strokeDashoffset={circ * (1 - pct)}
        strokeLinecap="round"
        style={{transition:'stroke-dashoffset .6s ease'}}/>
    </svg>
  )
}

export default function Dashboard() {
  const [rows,    setRows]    = useState([])
  const [cb,      setCb]      = useState({})
  const [teams,   setTeams]   = useState({})
  const [cache,   setCache]   = useState(null)
  const [loading, setLoading] = useState(true)
  const [isMock,  setIsMock]  = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([
      gw.get('/api/dashboard').catch(()=>null),
      gw.get('/api/providers/status').catch(()=>null),
      cp.get('/teams').catch(()=>null),
      gw.get('/api/cache/stats').catch(()=>null),
    ]).then(([d, s, t, c]) => {
      if (d) { setRows(d.data.dashboard||[]); setIsMock(false) }
      else   { setRows(MOCK_DASHBOARD.dashboard); setIsMock(true) }

      setCb(s ? (s.data.circuit_breakers||{}) : MOCK_PROVIDERS.circuit_breakers)

      const teamList = t ? (t.data.teams||[]) : MOCK_TEAMS.teams
      const teamMap  = {}
      teamList.forEach(tm => { teamMap[tm.name] = tm })
      setTeams(teamMap)

      setCache(c ? c.data : MOCK_CACHE)
    }).finally(()=>setLoading(false))
  }, [])

  useEffect(()=>{ load() },[load])

  const totalReq    = rows.reduce((s,r)=>s+(r.total_requests||0), 0)
  const totalSpend  = rows.reduce((s,r)=>s+parseFloat(r.total_spend_inr||0), 0)
  const totalBudget = Object.values(teams).reduce((s,t)=>s+(parseFloat(t.budget_inr)||0), 0)
  const maxP95      = Math.max(...rows.map(r=>r.p95_latency_ms||0), 1)
  const totalErrors = rows.reduce((s,r)=>s+(r.errors||0), 0)
  const avgErrPct   = rows.length
    ? rows.reduce((s,r)=>s+parseFloat(r.error_rate_pct||0),0)/rows.length : 0

  const hitRate     = cache?.platform?.hit_rate ?? 0
  const hitRatePct  = (hitRate * 100).toFixed(1)
  const totalHits   = cache?.platform?.total_hits ?? 0
  const totalEntries= cache?.platform?.total_entries ?? 0

  // Build a name→cache-row map for the per-team table
  const cacheByTeam = {}
  ;(cache?.per_team || []).forEach(r => { cacheByTeam[r.team_name] = r })

  const cards = [
    { label:'Total Requests', val: totalReq.toLocaleString(),           sub:'all teams',           icon:'◎', accent:'var(--red)',   seed:0 },
    { label:'Total Spend',    val:`₹${totalSpend.toFixed(2)}`,          sub:'INR this period',     icon:'◈', accent:'var(--green)', seed:3 },
    { label:'Cache Hit Rate', val:`${hitRatePct}%`,                     sub:`${totalHits}/${totalEntries} served from cache`, icon:'⟡', accent:'var(--cyan)', seed:6 },
    { label:'Error Rate',     val:`${avgErrPct.toFixed(2)}%`,           sub:`${totalErrors} errors total`, icon:'⊗', accent:'var(--red)', seed:9 },
  ]

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Platform Overview</div>
          <div className="ph-sub">Real-time metrics · all teams · all providers</div>
        </div>
        <div className="row">
          {isMock && <span className="demo-pill">⚡ Demo data</span>}
          <button className="btn btn-ghost btn-sm" onClick={load}>
            {loading ? <span className="spin"/> : '↻'} Refresh
          </button>
        </div>
      </div>

      <div className="pb">

        {/* ── Stat cards ───────────────────────────────────────────── */}
        <div className="stat-grid mb3">
          {cards.map((c,i)=>(
            <div key={c.label} className="stat" style={{'--accent':c.accent}}>
              <div className="stat-bg">{c.icon}</div>
              <div className="stat-lbl">{c.label}</div>
              <div className="stat-val" style={{color:c.accent}}>{c.val}</div>
              <div className="stat-sub">{c.sub}</div>
              <div className="spark">
                <ResponsiveContainer width="100%" height={26}>
                  <AreaChart data={spark(c.seed)} margin={{top:0,right:0,bottom:0,left:0}}>
                    <defs>
                      <linearGradient id={`sg${i}`} x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%"  stopColor={c.accent} stopOpacity={.35}/>
                        <stop offset="95%" stopColor={c.accent} stopOpacity={0}/>
                      </linearGradient>
                    </defs>
                    <Area type="monotone" dataKey="v" stroke={c.accent} strokeWidth={1.5}
                      fill={`url(#sg${i})`} dot={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          ))}
        </div>

        {/* ── Charts row ───────────────────────────────────────────── */}
        <div className="g21 mb3">

          {/* Spend bar chart */}
          <div className="card">
            <div className="card-h">Spend by Team (₹)</div>
            <div className="card-b">
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={rows} margin={{top:4,right:8,bottom:0,left:-8}}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,.04)" vertical={false}/>
                  <XAxis dataKey="team_name" tick={{fill:'var(--tx3)',fontSize:11}} axisLine={false} tickLine={false}/>
                  <YAxis tick={{fill:'var(--tx3)',fontSize:11}} axisLine={false} tickLine={false} tickFormatter={v=>`₹${v}`}/>
                  <Tooltip content={<Tip/>}/>
                  <Bar dataKey="total_spend_inr" name="Spend ₹" radius={[6,6,0,0]} maxBarSize={44}>
                    {rows.map((_,i)=><Cell key={i} fill={PAL[i%PAL.length]} fillOpacity={.8}/>)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Right column: circuit breakers + cache summary */}
          <div style={{display:'flex',flexDirection:'column',gap:12}}>

            {/* Circuit breakers */}
            <div className="card" style={{flex:'0 0 auto'}}>
              <div className="card-h">
                Circuit Breakers
                <span style={{fontSize:11,fontWeight:400,color:'var(--tx3)'}}>
                  {Object.values(cb).filter(s=>s==='closed').length}/{Object.keys(cb).length} healthy
                </span>
              </div>
              <div className="card-b">
                {Object.keys(cb).length===0
                  ? <div style={{fontSize:12,color:'var(--tx3)'}}>No providers — add API keys to .env</div>
                  : Object.entries(cb).map(([name,state])=>(
                      <div key={name} className="cb-row">
                        <div>
                          <div className="cb-name">{name}</div>
                          <div className="cb-sub">LLM provider</div>
                        </div>
                        <div className={`cb-state ${state}`}>
                          {state==='closed'?'✓ closed':state==='open'?'✗ open':'~ half-open'}
                        </div>
                      </div>
                    ))
                }
                {totalBudget > 0 && (
                  <div style={{marginTop:14,paddingTop:14,borderTop:'1px solid var(--border)'}}>
                    <div style={{fontSize:11,fontWeight:700,color:'var(--tx3)',
                      letterSpacing:'.07em',marginBottom:8}}>PLATFORM BUDGET</div>
                    <ProgressBar
                      value={totalSpend} max={totalBudget}
                      fmt={`₹${totalSpend.toFixed(2)} / ₹${totalBudget.toFixed(2)}`}
                    />
                  </div>
                )}
              </div>
            </div>

            {/* Cache hit rate summary */}
            <div className="card" style={{flex:'1 1 auto'}}>
              <div className="card-h">Semantic Cache</div>
              <div className="card-b">
                {/* Platform ring + numbers */}
                <div style={{display:'flex',alignItems:'center',gap:16,marginBottom:16}}>
                  <div style={{position:'relative',flexShrink:0}}>
                    <CacheRing rate={hitRate} size={64}/>
                    <div style={{
                      position:'absolute',inset:0,display:'flex',
                      alignItems:'center',justifyContent:'center',
                      fontSize:13,fontWeight:800,
                      color: hitRate>0.5?'var(--green)':hitRate>0.2?'var(--gold)':'var(--tx3)',
                    }}>
                      {hitRatePct}%
                    </div>
                  </div>
                  <div>
                    <div style={{fontSize:13,fontWeight:700,color:'var(--tx1)',marginBottom:4}}>
                      Platform Hit Rate
                    </div>
                    <div style={{fontSize:11.5,color:'var(--tx3)',lineHeight:1.6}}>
                      {totalHits} hits · {totalEntries} entries<br/>
                      TTL: 1 h · threshold: 0.92
                    </div>
                  </div>
                </div>

                {/* Per-team mini bars */}
                <div style={{display:'flex',flexDirection:'column',gap:8}}>
                  {(cache?.per_team||[]).filter(r=>r.total_entries>0).map(r=>(
                    <div key={r.team_name}>
                      <div style={{display:'flex',justifyContent:'space-between',
                        fontSize:11,marginBottom:3}}>
                        <span style={{color:'var(--tx2)',fontWeight:600}}>{r.team_name}</span>
                        <span style={{
                          fontFamily:'monospace',
                          color: r.hit_rate>0.5?'var(--green)':r.hit_rate>0.2?'var(--gold)':'var(--tx3)',
                        }}>
                          {(r.hit_rate*100).toFixed(0)}% · {r.total_hits} hits
                        </span>
                      </div>
                      <ProgressBar
                        value={r.hit_rate} max={1}
                        color={r.hit_rate>0.5?'var(--green)':r.hit_rate>0.2?'var(--gold)':'var(--tx3)'}
                      />
                    </div>
                  ))}
                  {(cache?.per_team||[]).filter(r=>r.total_entries>0).length===0 && (
                    <div style={{fontSize:12,color:'var(--tx3)'}}>
                      No cache entries yet — make repeated requests to see cache hits
                    </div>
                  )}
                </div>
              </div>
            </div>

          </div>
        </div>

        {/* ── Per-team metrics table ────────────────────────────────── */}
        <div className="card">
          <div className="card-h">Per-Team Metrics</div>
          <div className="card-b-p0">
            <table className="tbl">
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Requests</th>
                  <th>Errors</th>
                  <th>Error %</th>
                  <th>p50</th>
                  <th>p95</th>
                  <th style={{minWidth:90}}>Latency</th>
                  <th>Spend ₹</th>
                  <th style={{minWidth:120}}>Budget (₹)</th>
                  <th style={{minWidth:100}}>Cache hits</th>
                </tr>
              </thead>
              <tbody>
                {rows.length===0 && !loading && (
                  <tr>
                    <td colSpan={10} style={{textAlign:'center',
                      color:'var(--tx3)',padding:'32px 16px'}}>
                      No data yet — make requests through the gateway
                    </td>
                  </tr>
                )}
                {rows.map((r,i)=>{
                  const p95     = r.p95_latency_ms||0
                  const latPct  = Math.min(100,(p95/maxP95)*100)
                  const ep      = parseFloat(r.error_rate_pct||0)
                  const team    = teams[r.team_name] || {}
                  const spend   = parseFloat(r.total_spend_inr||0)
                  const budget  = parseFloat(team.budget_inr)||0
                  const cr      = cacheByTeam[r.team_name]
                  const cHits   = cr?.total_hits   ?? 0
                  const cTotal  = cr?.total_entries ?? 0
                  const cRate   = cr?.hit_rate      ?? 0

                  return (
                    <tr key={r.team_name}>
                      <td>
                        <div style={{display:'flex',alignItems:'center',gap:8}}>
                          <div style={{width:8,height:8,borderRadius:'50%',
                            background:PAL[i%PAL.length],flexShrink:0,
                            boxShadow:`0 0 6px ${PAL[i%PAL.length]}`}}/>
                          <span style={{fontWeight:600}}>{r.team_name}</span>
                        </div>
                      </td>
                      <td>{(r.total_requests||0).toLocaleString()}</td>
                      <td>{r.errors||0}</td>
                      <td>
                        <span className={`chip ${ep>1?'c-red':ep>0?'c-gold':'c-green'}`}>
                          {r.error_rate_pct}%
                        </span>
                      </td>
                      <td style={{color:'var(--tx2)'}}>
                        {r.p50_latency_ms?`${Math.round(r.p50_latency_ms)}ms`:'—'}
                      </td>
                      <td style={{color:'var(--tx2)'}}>
                        {p95?`${Math.round(p95)}ms`:'—'}
                      </td>
                      <td>
                        <div className="lat-bar">
                          <div className="lat-fill" style={{width:`${latPct}%`}}/>
                        </div>
                      </td>
                      <td className="mono">₹{spend.toFixed(4)}</td>
                      <td>
                        {budget > 0 ? (
                          <ProgressBar
                            value={spend} max={budget}
                            fmt={`₹${spend.toFixed(2)} / ₹${budget}`}
                          />
                        ) : (
                          <span style={{color:'var(--tx3)',fontSize:11}}>No limit</span>
                        )}
                      </td>
                      <td>
                        {cTotal > 0 ? (
                          <div>
                            <div style={{fontSize:11,fontFamily:'monospace',
                              color: cRate>0.5?'var(--green)':cRate>0.2?'var(--gold)':'var(--tx3)',
                              marginBottom:3}}>
                              {(cRate*100).toFixed(0)}% · {cHits}/{cTotal}
                            </div>
                            <ProgressBar
                              value={cRate} max={1}
                              color={cRate>0.5?'var(--green)':cRate>0.2?'var(--gold)':'var(--tx3)'}
                            />
                          </div>
                        ) : (
                          <span style={{color:'var(--tx3)',fontSize:11}}>—</span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>

      </div>
    </>
  )
}
