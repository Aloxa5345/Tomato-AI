import React, { useEffect, useState } from 'react'
import { agent } from '../api'
import { MOCK_ORDERS } from '../mock'

const SUGGESTIONS = [
  'I want a refund for order ORD-001',
  "Shoes don't fit, return ORD-002",
  'Where is my order ORD-003?',
  'Wrong item in ORD-004, please refund',
]

const statusChip = s =>
  ({ delivered: 'c-green', in_transit: 'c-gold', cancelled: 'c-red' }[s] || 'c-gray')
const refundChip = s =>
  ({ approved: 'c-green', pending: 'c-gold', rejected: 'c-red' }[s] || 'c-gray')
const providerChip = p => {
  if (!p) return <span className="chip c-gray">—</span>
  if (p === 'cache')     return <span className="chip c-cyan">⚡ cache</span>
  if (p === 'openai')    return <span className="chip c-purple">openai</span>
  if (p === 'anthropic') return <span className="chip c-gold">anthropic</span>
  return <span className="chip c-dark">{p}</span>
}

export default function Agent() {
  const [orders,  setOrders]  = useState([])
  const [isMock,  setIsMock]  = useState(false)
  const [input,   setInput]   = useState('')
  const [model,   setModel]   = useState('auto')
  const [loading, setLoading] = useState(false)
  const [result,  setResult]  = useState(null)
  const [err,     setErr]     = useState('')

  const loadOrders = () =>
    agent.get('/orders')
      .then(r => { setOrders(r.data.orders || []); setIsMock(false) })
      .catch(() => { setOrders(MOCK_ORDERS.orders); setIsMock(true) })

  useEffect(() => { loadOrders() }, [])

  const run = async () => {
    if (!input.trim()) return
    setLoading(true); setErr(''); setResult(null)
    try {
      const r = await agent.post('/resolve', { message: input, model })
      setResult(r.data)
      loadOrders()
    } catch (e) {
      setErr(e.response?.data?.detail || e.message)
    } finally {
      setLoading(false)
    }
  }

  const totalCost    = result?.total_cost_inr    ?? 0
  const totalLatency = result?.total_latency_ms  ?? 0
  const callCount    = result?.trace?.length      ?? 0

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Refund Resolution Agent</div>
          <div className="ph-sub">
            Tool-calling agent · all LLM calls route through the Tomato gateway
          </div>
        </div>
        {isMock && <span className="demo-pill">⚡ Demo — start agent service</span>}
      </div>

      <div className="pb">
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>

          {/* ── Left column ──────────────────────────────────────── */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>

            {/* Input card */}
            <div className="card">
              <div className="card-h">Customer Request</div>
              <div className="card-b">
                <div className="field">
                  <label className="lbl">Message</label>
                  <textarea className="tea" rows={3}
                    placeholder="e.g. I want a refund for order ORD-001"
                    value={input}
                    onChange={e => setInput(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && e.ctrlKey && run()} />
                </div>

                {/* Quick-fill suggestions */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginBottom: 12 }}>
                  {SUGGESTIONS.map(s => (
                    <button key={s} className="btn btn-ghost btn-sm"
                      style={{ fontSize: 11 }} onClick={() => setInput(s)}>
                      {s.length > 38 ? s.slice(0, 38) + '…' : s}
                    </button>
                  ))}
                </div>

                <div className="row">
                  <select className="sel" style={{ maxWidth: 220 }}
                    value={model} onChange={e => setModel(e.target.value)}>
                    <option value="auto">auto (team policy)</option>
                    <option value="gpt-4o-mini">gpt-4o-mini</option>
                    <option value="claude-3-haiku-20240307">claude-3-haiku</option>
                  </select>
                  <button className="btn btn-red" onClick={run} disabled={loading}>
                    {loading ? <><span className="spin" /> Running…</> : '▶ Run Agent'}
                  </button>
                  <span style={{ fontSize: 11, color: 'var(--tx3)' }}>Ctrl+Enter</span>
                </div>
              </div>
            </div>

            {/* Error */}
            {err && (
              <div style={{
                padding: '10px 14px', borderRadius: 9, fontSize: 12.5,
                background: 'rgba(255,61,74,.08)', border: '1px solid rgba(255,61,74,.2)',
                color: '#ff7a85',
              }}>
                ✗ {err}
              </div>
            )}

            {/* Agent response */}
            {result && (
              <div className="card">
                <div className="card-h">
                  Agent Response
                  <div style={{ display: 'flex', gap: 10, fontSize: 11, color: 'var(--tx3)', fontWeight: 400 }}>
                    <span style={{ color: 'var(--gold)' }}>
                      ₹{parseFloat(totalCost).toFixed(5)}
                    </span>
                    <span>{callCount} LLM {callCount === 1 ? 'call' : 'calls'}</span>
                    <span>{totalLatency}ms total</span>
                  </div>
                </div>
                <div className="card-b">
                  <p style={{ whiteSpace: 'pre-wrap', lineHeight: 1.65, fontSize: 13.5, margin: 0 }}>
                    {result.response}
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* ── Right column ─────────────────────────────────────── */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>

            {/* Orders database */}
            <div className="card">
              <div className="card-h">
                Mock Orders Database
                <button className="btn btn-ghost btn-sm" onClick={loadOrders}>↻</button>
              </div>
              <div className="card-b-p0">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th>ID</th><th>Customer</th><th>Item</th>
                      <th>₹</th><th>Status</th><th>Refund</th>
                    </tr>
                  </thead>
                  <tbody>
                    {orders.map(o => (
                      <tr key={o.order_id}>
                        <td><code>{o.order_id}</code></td>
                        <td style={{ fontSize: 11.5 }}>{o.customer_name}</td>
                        <td style={{
                          maxWidth: 110, overflow: 'hidden',
                          textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: 11.5,
                        }}>
                          {o.item}
                        </td>
                        <td>{o.amount_inr.toLocaleString('en-IN')}</td>
                        <td><span className={`chip ${statusChip(o.status)}`}>{o.status}</span></td>
                        <td>
                          <span className={`chip ${refundChip(o.refund_status)}`}>
                            {o.refund_status || '—'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Tool-call trace */}
            {result?.trace?.length > 0 && (
              <div className="card">
                <div className="card-h">
                  Gateway Trace
                  <span style={{ fontSize: 11, color: 'var(--tx3)', fontWeight: 400 }}>
                    {callCount} LLM {callCount === 1 ? 'call' : 'calls'} through gateway
                  </span>
                </div>
                <div className="card-b-p0">
                  <table className="tbl" style={{ fontSize: 11.5 }}>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Provider</th>
                        <th>Model</th>
                        <th>Tool</th>
                        <th>Latency</th>
                        <th>Cost ₹</th>
                        <th>Cache</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.trace.map(t => (
                        <tr key={t.iteration}>
                          <td style={{ color: 'var(--tx3)' }}>{t.iteration + 1}</td>
                          <td>{providerChip(t.provider)}</td>
                          <td style={{ fontSize: 10.5, color: 'var(--tx2)', maxWidth: 120,
                            overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {t.model || '—'}
                          </td>
                          <td>
                            {t.tool_call
                              ? <code style={{ fontSize: 10 }}>{t.tool_call.name}</code>
                              : <span style={{ color: 'var(--green)', fontSize: 11 }}>✓ final</span>}
                          </td>
                          <td style={{
                            fontWeight: 600,
                            color: (t.latency_ms || 0) < 300 ? 'var(--green)' : 'var(--gold)',
                          }}>
                            {t.latency_ms ? `${t.latency_ms}ms` : '—'}
                          </td>
                          <td className="mono">₹{parseFloat(t.cost_inr || 0).toFixed(5)}</td>
                          <td>
                            {t.cache_hit
                              ? <span className="chip c-cyan" style={{ fontSize: 10 }}>HIT</span>
                              : <span className="chip c-gray" style={{ fontSize: 10 }}>—</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Tool results expandable */}
                {result.trace.some(t => t.tool_call) && (
                  <div style={{ padding: '10px 16px', borderTop: '1px solid var(--border)' }}>
                    <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--tx3)',
                      letterSpacing: '.07em', marginBottom: 8 }}>TOOL RESULTS</div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {result.trace.filter(t => t.tool_call).map(t => (
                        <div key={t.iteration} style={{
                          padding: '8px 11px', borderRadius: 8,
                          background: 'rgba(0,0,0,.25)', border: '1px solid var(--border)',
                          fontSize: 11,
                        }}>
                          <div style={{ display: 'flex', gap: 8, marginBottom: 4 }}>
                            <code style={{ fontSize: 10 }}>{t.tool_call.name}</code>
                            <span style={{ color: 'var(--tx3)' }}>
                              {JSON.stringify(t.tool_call.args)}
                            </span>
                          </div>
                          <div style={{ color: 'var(--green)', fontFamily: 'monospace' }}>
                            {JSON.stringify(t.tool_call.result)}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

        </div>
      </div>
    </>
  )
}
