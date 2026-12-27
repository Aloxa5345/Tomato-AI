import React, { useEffect, useState, useCallback } from 'react'
import { gw } from '../api'
import { MOCK_PROMPTS } from '../mock'

/* ── Variable chip ──────────────────────────────────────────── */
function VarChip({ name }) {
  return (
    <code style={{
      fontSize: 11, padding: '2px 7px', borderRadius: 5,
      background: 'rgba(167,139,250,.12)', border: '1px solid rgba(167,139,250,.25)',
      color: 'var(--purple, #a78bfa)', fontFamily: 'JetBrains Mono, monospace',
    }}>
      {`{{${name}}}`}
    </code>
  )
}

/* ── Inline message ─────────────────────────────────────────── */
function Msg({ msg }) {
  if (!msg?.text) return null
  const ok = msg.type === 'ok'
  return (
    <div style={{
      padding: '10px 14px', borderRadius: 9, fontSize: 12.5,
      marginBottom: 14,
      background: ok ? 'rgba(52,211,153,.08)' : 'rgba(255,61,74,.08)',
      border: `1px solid ${ok ? 'rgba(52,211,153,.2)' : 'rgba(255,61,74,.2)'}`,
      color: ok ? 'var(--green)' : '#ff7a85',
      whiteSpace: 'pre-wrap', wordBreak: 'break-word',
    }}>
      {ok ? '✓ ' : '✗ '}{msg.text}
    </div>
  )
}

/* ══ Main component ══════════════════════════════════════════ */
export default function Prompts() {
  const [prompts,  setPrompts]  = useState([])
  const [loading,  setLoading]  = useState(false)
  const [isMock,   setIsMock]   = useState(false)
  const [preview,  setPreview]  = useState(null)   // prompt object being viewed
  const [msg,      setMsg]      = useState({ text: '', type: '' })

  /* Create form */
  const [form, setForm] = useState({ name: '', content: '', variables: '' })

  /* Render panel state */
  const [renderVars, setRenderVars]       = useState({})   // { varName: value }
  const [rendered,   setRendered]         = useState(null) // { rendered, missing }
  const [renderMsg,  setRenderMsg]        = useState(null)

  /* ── Load ── */
  const load = useCallback(() => {
    setLoading(true)
    gw.get('/api/prompts')
      .then(r => { setPrompts(r.data.prompts || []); setIsMock(false) })
      .catch(() => { setPrompts(MOCK_PROMPTS.prompts); setIsMock(true) })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  /* ── Save version ── */
  const save = async () => {
    if (!form.name.trim() || !form.content.trim()) {
      setMsg({ text: 'Name and content required', type: 'error' }); return
    }
    try {
      const r = await gw.post('/api/prompts', {
        name:      form.name.trim(),
        content:   form.content,
        variables: form.variables
          ? form.variables.split(',').map(s => s.trim()).filter(Boolean)
          : [],
      })
      setMsg({ text: `Saved as v${r.data.version}  (variables: ${(r.data.variables||[]).join(', ') || 'none'})`, type: 'ok' })
      setForm({ name: '', content: '', variables: '' })
      load()
    } catch (e) {
      setMsg({ text: e.response?.data?.detail || e.message, type: 'error' })
    }
  }

  /* ── Promote ── */
  const promote = async (name, version) => {
    try {
      const r = await gw.post(`/api/prompts/${name}/promote`, { version })
      setMsg({ text: r.data.message, type: 'ok' })
      load()
    } catch (e) {
      setMsg({ text: e.response?.data?.detail || e.message, type: 'error' })
    }
  }

  /* ── Open preview + init render vars ── */
  const openPreview = (p) => {
    if (preview?.id === p.id) { setPreview(null); setRendered(null); return }
    setPreview(p)
    setRendered(null)
    setRenderMsg(null)
    const init = {}
    ;(p.variables || []).forEach(v => { init[v] = '' })
    setRenderVars(init)
  }

  /* ── Render via API ── */
  const renderPrompt = async () => {
    if (!preview) return
    if (isMock) {
      // Client-side render for demo
      let out = preview.content
      const missing = []
      ;(preview.variables || []).forEach(v => {
        if (renderVars[v]) {
          out = out.replaceAll(`{{${v}}}`, renderVars[v])
        } else {
          missing.push(v)
        }
      })
      setRendered({ rendered: out, missing })
      return
    }
    try {
      const r = await gw.post(`/api/prompts/${preview.name}/render`, {
        version:   preview.version,
        variables: renderVars,
      })
      setRendered(r.data)
      setRenderMsg(null)
    } catch (e) {
      setRenderMsg({ text: e.response?.data?.detail || e.message, type: 'error' })
    }
  }

  /* ── Group by name ── */
  const grouped = prompts.reduce((acc, p) => {
    acc[p.name] = acc[p.name] || []
    acc[p.name].push(p)
    return acc
  }, {})

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Prompt Registry</div>
          <div className="ph-sub">Versioned prompts · variable interpolation · promote without redeployment</div>
        </div>
        {isMock && <span className="demo-pill">⚡ Demo data</span>}
      </div>

      <div className="pb">

        <Msg msg={msg} />

        <div className="g21 mb3">

          {/* ── Create form ───────────────────────────────────────── */}
          <div className="card">
            <div className="card-h">New Version</div>
            <div className="card-b">
              <div className="g2 mb1">
                <div className="field">
                  <label className="lbl">Prompt Name</label>
                  <input className="inp" placeholder="e.g. refund-classifier"
                    value={form.name}
                    onChange={e => setForm(f => ({ ...f, name: e.target.value }))} />
                </div>
                <div className="field">
                  <label className="lbl">Variables (comma-separated)</label>
                  <input className="inp" placeholder="customer_name, order_id"
                    value={form.variables}
                    onChange={e => setForm(f => ({ ...f, variables: e.target.value }))} />
                  <div style={{ fontSize: 11, color: 'var(--tx3)', marginTop: 4 }}>
                    Use as <code style={{ fontSize: 10.5 }}>{'{{variable_name}}'}</code> in content.
                    Variables are also auto-detected.
                  </div>
                </div>
              </div>
              <div className="field">
                <label className="lbl">Prompt Content</label>
                <textarea className="tea" rows={9}
                  placeholder={
                    'You are a helpful refund agent.\n' +
                    'Classify as APPROVE, REJECT, or ESCALATE.\n\n' +
                    'Customer: {{customer_name}}\nOrder: {{order_id}}'
                  }
                  value={form.content}
                  onChange={e => setForm(f => ({ ...f, content: e.target.value }))} />
              </div>
              <button className="btn btn-red" onClick={save}>Save Version</button>
            </div>
          </div>

          {/* ── Version list ──────────────────────────────────────── */}
          <div>
            <div className="card mb2">
              <div className="card-h">
                All Versions
                <button className="btn btn-ghost btn-sm" onClick={load}>
                  {loading ? <span className="spin" /> : '↻'}
                </button>
              </div>
              <div className="card-b-p0">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Ver</th>
                      <th>Variables</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.keys(grouped).length === 0 && !loading && (
                      <tr>
                        <td colSpan={5} style={{ textAlign: 'center', color: 'var(--tx3)', padding: '24px' }}>
                          No prompts yet — create one above
                        </td>
                      </tr>
                    )}
                    {Object.entries(grouped).map(([name, versions]) =>
                      versions.sort((a, b) => b.version - a.version).map((p, i) => (
                        <tr key={p.id}
                          style={preview?.id === p.id ? { background: 'rgba(255,61,74,.06)' } : {}}>
                          <td style={{ fontWeight: 600 }}>{i === 0 ? p.name : ''}</td>
                          <td><span className="chip c-purple">v{p.version}</span></td>
                          <td>
                            {(p.variables || []).length > 0
                              ? (p.variables || []).map(v => <VarChip key={v} name={v} />)
                              : <span style={{ color: 'var(--tx3)', fontSize: 11 }}>—</span>}
                          </td>
                          <td>
                            {p.is_active
                              ? <span className="chip c-green">● Active</span>
                              : <span className="chip c-gray">Inactive</span>}
                          </td>
                          <td>
                            <div style={{ display: 'flex', gap: 6 }}>
                              <button className="btn btn-ghost btn-sm"
                                onClick={() => openPreview(p)}>
                                {preview?.id === p.id ? 'Hide' : 'View'}
                              </button>
                              {!p.is_active && (
                                <button className="btn btn-outline btn-sm"
                                  onClick={() => promote(p.name, p.version)}>
                                  Promote
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            {/* ── Preview + render panel ── */}
            {preview && (
              <div className="card">
                <div className="card-h">
                  <span>
                    {preview.name}
                    <span className="chip c-purple" style={{ fontSize: 10, marginLeft: 8 }}>
                      v{preview.version}
                    </span>
                    {preview.is_active && (
                      <span className="chip c-green" style={{ fontSize: 10, marginLeft: 6 }}>
                        active
                      </span>
                    )}
                  </span>
                  <button className="btn btn-ghost btn-sm"
                    onClick={() => { setPreview(null); setRendered(null) }}>✕</button>
                </div>
                <div className="card-b">

                  {/* Raw template */}
                  <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--tx3)',
                    letterSpacing: '.07em', marginBottom: 8 }}>TEMPLATE</div>
                  <pre style={{ marginBottom: 16 }}>{preview.content}</pre>

                  {/* Variable inputs */}
                  {(preview.variables || []).length > 0 && (
                    <>
                      <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--tx3)',
                        letterSpacing: '.07em', marginBottom: 10 }}>RENDER VARIABLES</div>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px,1fr))', gap: 10, marginBottom: 12 }}>
                        {(preview.variables || []).map(v => (
                          <div key={v} className="field" style={{ margin: 0 }}>
                            <label className="lbl"><VarChip name={v} /></label>
                            <input className="inp" placeholder={`value for ${v}`}
                              value={renderVars[v] || ''}
                              onChange={e => setRenderVars(rv => ({ ...rv, [v]: e.target.value }))} />
                          </div>
                        ))}
                      </div>
                      <button className="btn btn-outline btn-sm" onClick={renderPrompt}
                        style={{ marginBottom: 14 }}>
                        ⟡ Render Preview
                      </button>
                      <Msg msg={renderMsg} />

                      {/* Rendered output */}
                      {rendered && (
                        <div>
                          <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--cyan)',
                            letterSpacing: '.07em', marginBottom: 8 }}>RENDERED OUTPUT</div>
                          {rendered.missing?.length > 0 && (
                            <div style={{ fontSize: 11.5, color: 'var(--gold)', marginBottom: 8 }}>
                              ⚠ Unfilled: {rendered.missing.map(v => <VarChip key={v} name={v} />)}
                            </div>
                          )}
                          <pre style={{
                            background: 'rgba(0,212,255,.04)',
                            border: '1px solid rgba(0,212,255,.15)',
                            borderRadius: 8, padding: '12px 14px',
                          }}>
                            {rendered.rendered}
                          </pre>
                        </div>
                      )}
                    </>
                  )}

                </div>
              </div>
            )}
          </div>

        </div>
      </div>
    </>
  )
}
