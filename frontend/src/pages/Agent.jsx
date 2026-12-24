import React, { useEffect, useState } from 'react'
import { agent } from '../api'
import { MOCK_ORDERS } from '../mock'

const SUGGESTIONS = [
  'I want a refund for order ORD-001',
  "Shoes don't fit, return ORD-002",
  'Where is my order ORD-003?',
  'Wrong item in ORD-004, please refund',
]

export default function Agent() {
  const [orders, setOrders]   = useState([])
  const [isMock, setIsMock]   = useState(false)
  const [input, setInput]     = useState('')
  const [model, setModel]     = useState('auto')
  const [loading, setLoading] = useState(false)
  const [result, setResult]   = useState(null)
  const [err, setErr]         = useState('')

  useEffect(() => {
    agent.get('/orders')
      .then(r => { setOrders(r.data.orders||[]); setIsMock(false) })
      .catch(() => { setOrders(MOCK_ORDERS.orders); setIsMock(true) })
  }, [])

  const run = async () => {
    if (!input.trim()) return
    setLoading(true); setErr(''); setResult(null)
    try {
      const r = await agent.post('/resolve', { message:input, model })
      setResult(r.data)
      agent.get('/orders').then(r=>setOrders(r.data.orders||[])).catch(()=>{})
    } catch(e) {
      setErr(e.response?.data?.detail||e.message)
    } finally { setLoading(false) }
  }

  const sc = s => ({ delivered:'c-green', in_transit:'c-gold', cancelled:'c-red' }[s]||'c-gray')
  const rc = s => ({ approved:'c-green', pending:'c-gold', rejected:'c-red' }[s]||'c-gray')

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Refund Resolution Agent</div>
          <div className="ph-sub">Tool-calling agent · all LLM calls route through the gateway</div>
        </div>
        {isMock && <span className="demo-pill">⚡ Demo — start agent service</span>}
      </div>

      <div className="pb">
        <div style={{display:'grid',gridTemplateColumns:'1fr 1fr',gap:16}}>

          {/* ── Left ── */}
          <div style={{display:'flex',flexDirection:'column',gap:14}}>

            {/* Input */}
            <div className="card">
              <div className="card-h">Customer Request</div>
              <div className="card-b">
                <div className="field">
                  <label className="lbl">Message</label>
                  <textarea className="tea" rows={3}
                    placeholder="e.g. I want a refund for order ORD-001"
                    value={input} onChange={e=>setInput(e.target.value)}
                    onKeyDown={e=>e.key==='Enter'&&e.ctrlKey&&run()}/>
                </div>
                <div style={{display:'flex',flexWrap:'wrap',gap:5,marginBottom:12}}>
                  {SUGGESTIONS.map(s=>(
                    <button key={s} className="btn btn-ghost btn-sm"
                      style={{fontSize:11}} onClick={()=>setInput(s)}>
                      {s.length>38?s.slice(0,38)+'…':s}
                    </button>
                  ))}
                </div>
                <div className="row">
                  <select className="sel" style={{maxWidth:200}} value={model} onChange={e=>setModel(e.target.value)}>
                    <option value="auto">auto (team policy)</option>
                    <option value="gpt-4o-mini">gpt-4o-mini</option>
                    <option value="claude-3-haiku-20240307">claude-3-haiku</option>
                  </select>
                  <button className="btn btn-red" onClick={run} disabled={loading}>
                    {loading ? <><span className="spin"/> Running…</> : '▶ Run Agent'}
                  </button>
                  <span style={{fontSize:11,color:'var(--tx3)'}}>Ctrl+Enter</span>
                </div>
              </div>
            </div>

            {err && (
              <div style={{padding:'10px 14px',borderRadius:9,background:'rgba(255,61,74,.08)',border:'1px solid rgba(255,61,74,.2)',color:'#ff7a85',fontSize:12.5}}>
                ✗ {err}
              </div>
            )}

            {result && (
              <div className="card">
                <div className="card-h">
                  Agent Response
                  <span style={{fontSize:11,color:'var(--tx3)',fontWeight:400}}>
                    ₹{parseFloat(result.total_cost_inr||0).toFixed(5)} · {result.trace?.length||0} calls
                  </span>
                </div>
                <div className="card-b">
                  <p style={{whiteSpace:'pre-wrap',lineHeight:1.65,fontSize:13.5,margin:0}}>
                    {result.response}
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* ── Right ── */}
          <div style={{display:'flex',flexDirection:'column',gap:14}}>

            {/* Orders */}
            <div className="card">
              <div className="card-h">Mock Orders Database</div>
              <div className="card-b-p0">
                <table className="tbl">
                  <thead>
                    <tr><th>ID</th><th>Item</th><th>₹</th><th>Status</th><th>Refund</th></tr>
                  </thead>
                  <tbody>
                    {orders.map(o=>(
                      <tr key={o.order_id}>
                        <td><code>{o.order_id}</code></td>
                        <td style={{maxWidth:120,overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap'}}>{o.item}</td>
                        <td>{o.amount_inr.toLocaleString()}</td>
                        <td><span className={`chip ${sc(o.status)}`}>{o.status}</span></td>
                        <td><span className={`chip ${rc(o.refund_status)}`}>{o.refund_status||'—'}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Trace */}
            {result?.trace?.length>0 && (
              <div className="card">
                <div className="card-h">Tool-Call Trace</div>
                <div className="card-b-p0">
                  <table className="tbl" style={{fontSize:11.5}}>
                    <thead>
                      <tr><th>#</th><th>Provider</th><th>Tool</th><th>Result preview</th><th>Cost ₹</th></tr>
                    </thead>
                    <tbody>
                      {result.trace.map(t=>(
                        <tr key={t.iteration}>
                          <td style={{color:'var(--tx3)'}}>{t.iteration}</td>
                          <td><span className="chip c-purple">{t.provider||'—'}</span></td>
                          <td>{t.tool_call ? <code>{t.tool_call.name}</code> : <span style={{color:'var(--tx3)'}}>final</span>}</td>
                          <td style={{maxWidth:160,overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap',color:'var(--tx2)',fontSize:11}}>
                            {t.tool_call ? JSON.stringify(t.tool_call.result) : '—'}
                          </td>
                          <td className="mono">₹{parseFloat(t.cost_inr||0).toFixed(5)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

        </div>
      </div>
    </>
  )
}
