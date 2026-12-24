import React, { useEffect, useState, useCallback } from 'react'
import { gw } from '../api'
import { MOCK_PROMPTS } from '../mock'

export default function Prompts() {
  const [prompts, setPrompts] = useState([])
  const [loading, setLoading] = useState(false)
  const [isMock, setIsMock]   = useState(false)
  const [preview, setPreview] = useState(null)
  const [msg, setMsg]         = useState({ text:'', type:'' })
  const [form, setForm]       = useState({ name:'', content:'', variables:'' })

  const load = useCallback(() => {
    setLoading(true)
    gw.get('/api/prompts')
      .then(r => { setPrompts(r.data.prompts||[]); setIsMock(false) })
      .catch(() => { setPrompts(MOCK_PROMPTS.prompts); setIsMock(true) })
      .finally(()=>setLoading(false))
  }, [])

  useEffect(()=>{ load() },[load])

  const save = async () => {
    if (!form.name.trim()||!form.content.trim()) {
      setMsg({text:'Name and content required',type:'error'}); return
    }
    try {
      const r = await gw.post('/api/prompts', {
        name: form.name.trim(),
        content: form.content,
        variables: form.variables ? form.variables.split(',').map(s=>s.trim()).filter(Boolean) : [],
      })
      setMsg({text:`Saved as v${r.data.version}`,type:'ok'})
      setForm({name:'',content:'',variables:''})
      load()
    } catch(e) {
      setMsg({text:e.response?.data?.detail||e.message,type:'error'})
    }
  }

  const promote = async (name, version) => {
    try {
      await gw.post(`/api/prompts/${name}/promote`, {version})
      setMsg({text:`${name} v${version} promoted — live immediately, no redeploy`,type:'ok'})
      load()
    } catch(e) {
      setMsg({text:e.response?.data?.detail||e.message,type:'error'})
    }
  }

  const grouped = prompts.reduce((acc,p) => {
    acc[p.name] = acc[p.name]||[]
    acc[p.name].push(p)
    return acc
  }, {})

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Prompt Registry</div>
          <div className="ph-sub">Versioned prompts · promote without redeployment</div>
        </div>
        {isMock && <span className="demo-pill">⚡ Demo data</span>}
      </div>

      <div className="pb">
        {msg.text && (
          <div className="mb2" style={{
            padding:'10px 14px',borderRadius:9,fontSize:12.5,
            background:msg.type==='ok'?'rgba(52,211,153,.08)':'rgba(255,61,74,.08)',
            border:`1px solid ${msg.type==='ok'?'rgba(52,211,153,.2)':'rgba(255,61,74,.2)'}`,
            color:msg.type==='ok'?'var(--green)':'#ff7a85',
          }}>
            {msg.type==='ok'?'✓ ':'✗ '}{msg.text}
          </div>
        )}

        <div className="g21 mb3">

          {/* ── Create form ── */}
          <div className="card">
            <div className="card-h">New Version</div>
            <div className="card-b">
              <div className="g2 mb1">
                <div className="field">
                  <label className="lbl">Prompt Name</label>
                  <input className="inp" placeholder="e.g. refund-classifier"
                    value={form.name} onChange={e=>setForm(f=>({...f,name:e.target.value}))}/>
                </div>
                <div className="field">
                  <label className="lbl">Variables (comma-separated)</label>
                  <input className="inp" placeholder="customer_name, order_id"
                    value={form.variables} onChange={e=>setForm(f=>({...f,variables:e.target.value}))}/>
                  <div style={{fontSize:11,color:'var(--tx3)',marginTop:4}}>Use as {'{{variable_name}}'} in content</div>
                </div>
              </div>
              <div className="field">
                <label className="lbl">Prompt Content</label>
                <textarea className="tea" rows={9}
                  placeholder={'You are a helpful refund agent.\nClassify the request as APPROVE, REJECT, or ESCALATE.\n\nCustomer: {{customer_name}}\nOrder: {{order_id}}'}
                  value={form.content}
                  onChange={e=>setForm(f=>({...f,content:e.target.value}))}/>
              </div>
              <button className="btn btn-red" onClick={save}>Save Version</button>
            </div>
          </div>

          {/* ── Version list ── */}
          <div>
            <div className="card mb2">
              <div className="card-h">
                All Versions
                <button className="btn btn-ghost btn-sm" onClick={load}>
                  {loading?<span className="spin"/>:'↻'}
                </button>
              </div>
              <div className="card-b-p0">
                <table className="tbl">
                  <thead>
                    <tr><th>Name</th><th>Ver</th><th>Status</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {Object.keys(grouped).length===0 && !loading && (
                      <tr><td colSpan={4} style={{textAlign:'center',color:'var(--tx3)',padding:'24px'}}>No prompts yet</td></tr>
                    )}
                    {Object.entries(grouped).map(([name,versions])=>
                      versions.sort((a,b)=>b.version-a.version).map((p,i)=>(
                        <tr key={p.id} style={preview?.id===p.id?{background:'rgba(255,61,74,.06)'}:{}}>
                          <td style={{fontWeight:600}}>{i===0?p.name:''}</td>
                          <td><span className="chip c-purple">v{p.version}</span></td>
                          <td>{p.is_active
                            ? <span className="chip c-green">● Active</span>
                            : <span className="chip c-gray">Inactive</span>}
                          </td>
                          <td>
                            <div style={{display:'flex',gap:6}}>
                              <button className="btn btn-ghost btn-sm"
                                onClick={()=>setPreview(preview?.id===p.id?null:p)}>
                                {preview?.id===p.id?'Hide':'View'}
                              </button>
                              {!p.is_active && (
                                <button className="btn btn-outline btn-sm"
                                  onClick={()=>promote(p.name,p.version)}>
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

            {/* preview panel */}
            {preview && (
              <div className="card">
                <div className="card-h">
                  <span>{preview.name} <span className="chip c-purple" style={{fontSize:10}}>v{preview.version}</span></span>
                  <button className="btn btn-ghost btn-sm" onClick={()=>setPreview(null)}>✕</button>
                </div>
                <div className="card-b">
                  {(preview.variables||[]).length>0 && (
                    <div className="mb1" style={{display:'flex',gap:6,flexWrap:'wrap'}}>
                      {(preview.variables||[]).map(v=>(
                        <code key={v}>{`{{${v}}}`}</code>
                      ))}
                    </div>
                  )}
                  <pre>{preview.content}</pre>
                </div>
              </div>
            )}
          </div>

        </div>
      </div>
    </>
  )
}
