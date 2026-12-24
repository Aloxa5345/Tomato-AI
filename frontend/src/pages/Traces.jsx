import React, { useEffect, useState, useCallback } from 'react'
import { gw } from '../api'
import { MOCK_TRACES } from '../mock'

export default function Traces() {
  const [traces, setTraces]   = useState([])
  const [filter, setFilter]   = useState('')
  const [loading, setLoading] = useState(false)
  const [expanded, setExpanded] = useState(null)
  const [isMock, setIsMock]   = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    const url = filter ? `/api/traces?limit=100&team_id=${encodeURIComponent(filter)}` : '/api/traces?limit=100'
    gw.get(url)
      .then(r => { setTraces(r.data.traces||[]); setIsMock(false) })
      .catch(() => { setTraces(MOCK_TRACES.traces); setIsMock(true) })
      .finally(() => setLoading(false))
  }, [filter])

  useEffect(() => { load() }, [load])

  const toggle = id => setExpanded(e => e===id ? null : id)

  const providerChip = p => {
    if (!p) return <span className="chip c-gray">—</span>
    if (p==='cache')     return <span className="chip c-cyan">⚡ cache</span>
    if (p==='openai')    return <span className="chip c-purple">openai</span>
    if (p==='anthropic') return <span className="chip c-gold">anthropic</span>
    return <span className="chip c-dark">{p}</span>
  }

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Request Traces</div>
          <div className="ph-sub">Every request through the gateway · click row to expand</div>
        </div>
        <div className="row">
          {isMock && <span className="demo-pill">⚡ Demo data</span>}
          <span style={{fontSize:12,color:'var(--tx3)'}}>{traces.length} traces</span>
        </div>
      </div>

      <div className="pb">
        {/* Filter bar */}
        <div className="row mb3">
          <input className="inp" style={{maxWidth:280}} placeholder="Filter by team ID…"
            value={filter} onChange={e=>setFilter(e.target.value)}/>
          <button className="btn btn-red btn-sm" onClick={load}>
            {loading ? <span className="spin"/> : '↻'} Load
          </button>
        </div>

        <div className="card">
          <div className="card-b-p0" style={{overflowX:'auto'}}>
            <table className="tbl" style={{fontSize:'12.5px',whiteSpace:'nowrap'}}>
              <thead>
                <tr>
                  <th style={{width:28}}></th>
                  <th>Time</th><th>Provider</th><th>Model</th>
                  <th>Latency</th><th>Tokens</th><th>Cost ₹</th>
                  <th>Cache</th><th>Fallback</th><th>Policy</th><th>Status</th>
                </tr>
              </thead>
              <tbody>
                {traces.length===0 && !loading && (
                  <tr><td colSpan={11} style={{textAlign:'center',color:'var(--tx3)',padding:'36px'}}>
                    No traces yet — make requests through the gateway
                  </td></tr>
                )}
                {traces.map(t => (
                  <React.Fragment key={t.id}>
                    <tr onClick={()=>toggle(t.id)} style={{cursor:'pointer'}}>
                      <td style={{color:'var(--tx3)',textAlign:'center'}}>
                        {expanded===t.id ? '▾' : '▸'}
                      </td>
                      <td style={{color:'var(--tx2)'}}>{new Date(t.created_at).toLocaleTimeString()}</td>
                      <td>{providerChip(t.provider)}</td>
                      <td style={{color:'var(--tx2)',maxWidth:160,overflow:'hidden',textOverflow:'ellipsis'}}>
                        {t.model||'—'}
                      </td>
                      <td>
                        <span style={{fontWeight:600,color: (t.latency_ms||0)<100?'var(--green)':(t.latency_ms||0)<300?'var(--gold)':'var(--red)'}}>
                          {t.latency_ms!=null?`${t.latency_ms}ms`:'—'}
                        </span>
                      </td>
                      <td>{(t.prompt_tokens||0)+(t.completion_tokens||0)}</td>
                      <td className="mono">₹{parseFloat(t.cost_inr||0).toFixed(5)}</td>
                      <td>{t.cache_hit
                        ? <span className="chip c-cyan">HIT</span>
                        : <span className="chip c-gray">MISS</span>}
                      </td>
                      <td>{t.fallback_used
                        ? <span className="chip c-gold">YES</span>
                        : <span className="chip c-gray">NO</span>}
                      </td>
                      <td><span className="chip c-purple">{t.routing_policy||'—'}</span></td>
                      <td><span className={`chip ${t.status==='success'?'c-green':'c-red'}`}>{t.status}</span></td>
                    </tr>
                    {expanded===t.id && (
                      <tr className="detail-row">
                        <td colSpan={11}>
                          <div style={{display:'grid',gridTemplateColumns:'repeat(3,1fr)',gap:16,padding:'14px 16px',fontSize:12}}>
                            <div>
                              <div style={{color:'var(--tx3)',marginBottom:4,fontSize:11,fontWeight:700,letterSpacing:'.05em'}}>REQUEST ID</div>
                              <code>{t.request_id}</code>
                            </div>
                            <div>
                              <div style={{color:'var(--tx3)',marginBottom:4,fontSize:11,fontWeight:700,letterSpacing:'.05em'}}>TEAM ID</div>
                              <code>{t.team_id||'—'}</code>
                            </div>
                            <div>
                              <div style={{color:'var(--tx3)',marginBottom:4,fontSize:11,fontWeight:700,letterSpacing:'.05em'}}>TOKENS</div>
                              <span>prompt: <strong>{t.prompt_tokens||0}</strong> · completion: <strong>{t.completion_tokens||0}</strong></span>
                            </div>
                            {t.error_message && (
                              <div style={{gridColumn:'1/-1'}}>
                                <div style={{color:'var(--tx3)',marginBottom:4,fontSize:11,fontWeight:700,letterSpacing:'.05em'}}>ERROR</div>
                                <code style={{color:'#ff7a85'}}>{t.error_message}</code>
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
        </div>
      </div>
    </>
  )
}
