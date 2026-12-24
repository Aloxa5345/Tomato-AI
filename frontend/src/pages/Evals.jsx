import React, { useEffect, useState, useCallback } from 'react'
import { gw } from '../api'

export default function Evals() {
  const [datasets, setDatasets] = useState([])
  const [prompts, setPrompts]   = useState([])
  const [runs, setRuns]         = useState({})
  const [msg, setMsg]           = useState({ text:'', type:'' })
  const [dsForm, setDsForm]     = useState({ name:'', items:'' })
  const [rf, setRf]             = useState({
    name:'', prompt_a_name:'', prompt_a_version:1,
    prompt_b_name:'', prompt_b_version:2,
    model_a:'gpt-4o-mini', model_b:'claude-3-haiku-20240307',
    dataset_id:'', gateway_api_key:'',
  })

  const loadAll = useCallback(() => {
    gw.get('/api/evals/datasets').then(r=>setDatasets(r.data.datasets||[])).catch(()=>{})
    gw.get('/api/prompts').then(r=>setPrompts(r.data.prompts||[])).catch(()=>{})
  },[])

  useEffect(()=>{ loadAll() },[loadAll])

  const createDs = async () => {
    let items; try { items=JSON.parse(dsForm.items) }
    catch { setMsg({text:'Items must be valid JSON array',type:'error'}); return }
    try {
      await gw.post('/api/evals/datasets',{name:dsForm.name,items})
      setMsg({text:`Dataset "${dsForm.name}" created`,type:'ok'})
      setDsForm({name:'',items:''})
      loadAll()
    } catch(e) { setMsg({text:e.response?.data?.detail||e.message,type:'error'}) }
  }

  const startRun = async () => {
    try {
      const r = await gw.post('/api/evals/runs',{
        ...rf,
        prompt_a_version:parseInt(rf.prompt_a_version),
        prompt_b_version:parseInt(rf.prompt_b_version),
      })
      setMsg({text:`Run started: ${r.data.run_id}`,type:'ok'})
      poll(r.data.run_id)
    } catch(e) { setMsg({text:e.response?.data?.detail||e.message,type:'error'}) }
  }

  const poll = (id) => {
    const p = async () => {
      try {
        const r = await gw.get(`/api/evals/runs/${id}`)
        setRuns(prev=>({...prev,[id]:r.data}))
        if (r.data.status==='running'||r.data.status==='pending') setTimeout(p,3000)
      } catch {}
    }
    p()
  }

  const names = [...new Set(prompts.map(p=>p.name))]
  const msgStyle = (type) => ({
    padding:'10px 14px',borderRadius:9,fontSize:12.5,marginBottom:16,
    background:type==='ok'?'rgba(52,211,153,.08)':'rgba(255,61,74,.08)',
    border:`1px solid ${type==='ok'?'rgba(52,211,153,.2)':'rgba(255,61,74,.2)'}`,
    color:type==='ok'?'var(--green)':'#ff7a85',
  })

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Eval Runner</div>
          <div className="ph-sub">Compare prompt v1 vs v2 across models on accuracy, latency and cost</div>
        </div>
      </div>

      <div className="pb">
        {msg.text && <div style={msgStyle(msg.type)}>{msg.type==='ok'?'✓ ':'✗ '}{msg.text}</div>}

        <div className="g2 mb3">
          {/* Create dataset */}
          <div className="card">
            <div className="card-h">Create Eval Dataset</div>
            <div className="card-b">
              <div className="field">
                <label className="lbl">Dataset Name</label>
                <input className="inp" placeholder="e.g. refund-test-v1"
                  value={dsForm.name} onChange={e=>setDsForm(f=>({...f,name:e.target.value}))}/>
              </div>
              <div className="field">
                <label className="lbl">Items (JSON array)</label>
                <textarea className="tea" rows={6}
                  placeholder={'[\n  {"input": "Refund order ORD-001", "expected_output": "APPROVE"},\n  {"input": "Refund ORD-003", "expected_output": "REJECT"}\n]'}
                  value={dsForm.items} onChange={e=>setDsForm(f=>({...f,items:e.target.value}))}/>
              </div>
              <button className="btn btn-red" onClick={createDs}>Create Dataset</button>
            </div>
          </div>

          {/* Datasets list */}
          <div className="card">
            <div className="card-h">
              Existing Datasets
              <button className="btn btn-ghost btn-sm" onClick={loadAll}>↻</button>
            </div>
            <div className="card-b-p0">
              <table className="tbl">
                <thead><tr><th>Name</th><th>ID</th></tr></thead>
                <tbody>
                  {datasets.length===0
                    ? <tr><td colSpan={2} style={{textAlign:'center',color:'var(--tx3)',padding:'24px'}}>No datasets yet</td></tr>
                    : datasets.map(d=>(
                        <tr key={d.id}>
                          <td style={{fontWeight:600}}>{d.name}</td>
                          <td><code style={{fontSize:10.5}}>{d.id}</code></td>
                        </tr>
                      ))
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>

        {/* Run form */}
        <div className="card mb3">
          <div className="card-h">Start Comparison Run</div>
          <div className="card-b">
            <div className="g3 mb1">
              <div className="field">
                <label className="lbl">Run Name</label>
                <input className="inp" placeholder="e.g. v1-vs-v2-haiku"
                  value={rf.name} onChange={e=>setRf(f=>({...f,name:e.target.value}))}/>
              </div>
              <div className="field">
                <label className="lbl">Dataset</label>
                <select className="sel" value={rf.dataset_id} onChange={e=>setRf(f=>({...f,dataset_id:e.target.value}))}>
                  <option value="">— select —</option>
                  {datasets.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </div>
              <div className="field">
                <label className="lbl">Gateway API Key</label>
                <input className="inp" placeholder="tm-…"
                  value={rf.gateway_api_key} onChange={e=>setRf(f=>({...f,gateway_api_key:e.target.value}))}/>
              </div>
            </div>
            <div className="g2 mb1" style={{borderTop:'1px solid var(--border)',paddingTop:14}}>
              <div>
                <div style={{fontSize:11,fontWeight:700,color:'var(--red)',letterSpacing:'.06em',marginBottom:10}}>PROMPT A</div>
                <div className="g2">
                  <div className="field">
                    <label className="lbl">Name</label>
                    <select className="sel" value={rf.prompt_a_name} onChange={e=>setRf(f=>({...f,prompt_a_name:e.target.value}))}>
                      <option value="">— select —</option>
                      {names.map(n=><option key={n} value={n}>{n}</option>)}
                    </select>
                  </div>
                  <div className="field">
                    <label className="lbl">Version</label>
                    <input className="inp" type="number" min={1} value={rf.prompt_a_version}
                      onChange={e=>setRf(f=>({...f,prompt_a_version:e.target.value}))}/>
                  </div>
                </div>
                <div className="field">
                  <label className="lbl">Model</label>
                  <input className="inp" value={rf.model_a} onChange={e=>setRf(f=>({...f,model_a:e.target.value}))}/>
                </div>
              </div>
              <div>
                <div style={{fontSize:11,fontWeight:700,color:'var(--cyan)',letterSpacing:'.06em',marginBottom:10}}>PROMPT B</div>
                <div className="g2">
                  <div className="field">
                    <label className="lbl">Name</label>
                    <select className="sel" value={rf.prompt_b_name} onChange={e=>setRf(f=>({...f,prompt_b_name:e.target.value}))}>
                      <option value="">— select —</option>
                      {names.map(n=><option key={n} value={n}>{n}</option>)}
                    </select>
                  </div>
                  <div className="field">
                    <label className="lbl">Version</label>
                    <input className="inp" type="number" min={1} value={rf.prompt_b_version}
                      onChange={e=>setRf(f=>({...f,prompt_b_version:e.target.value}))}/>
                  </div>
                </div>
                <div className="field">
                  <label className="lbl">Model</label>
                  <input className="inp" value={rf.model_b} onChange={e=>setRf(f=>({...f,model_b:e.target.value}))}/>
                </div>
              </div>
            </div>
            <button className="btn btn-red" onClick={startRun}>▶ Run Eval</button>
          </div>
        </div>

        {/* Results */}
        {Object.values(runs).length>0 && (
          <div className="card">
            <div className="card-h">Results</div>
            <div className="card-b" style={{display:'flex',flexDirection:'column',gap:16}}>
              {Object.values(runs).map(run=>(
                <div key={run.id} style={{padding:16,borderRadius:10,background:'rgba(0,0,0,.2)',border:'1px solid var(--border)'}}>
                  <div className="row mb2">
                    <span style={{fontWeight:700}}>{run.name}</span>
                    <span className={`chip ${
                      run.status==='completed'?'c-green':run.status==='running'?'c-gold':run.status==='failed'?'c-red':'c-gray'
                    }`}>{run.status}</span>
                    {(run.status==='pending'||run.status==='running') && <span className="spin"/>}
                  </div>
                  {run.status==='completed' && run.results && (
                    <div className="g3">
                      {['a','b'].map(side=>{
                        const r = run.results[`prompt_${side}`]
                        if (!r) return null
                        const color = side==='a'?'var(--red)':'var(--cyan)'
                        return (
                          <div key={side} style={{padding:12,borderRadius:9,background:'rgba(0,0,0,.2)',border:`1px solid ${color}33`}}>
                            <div style={{fontSize:11,fontWeight:800,color,letterSpacing:'.07em',marginBottom:8}}>PROMPT {side.toUpperCase()}</div>
                            <div style={{display:'flex',flexDirection:'column',gap:5,fontSize:12.5}}>
                              <div>Avg latency: <strong>{r.avg_latency_ms?`${r.avg_latency_ms}ms`:'—'}</strong></div>
                              <div>Total cost: <strong>₹{r.total_cost_inr?.toFixed(5)??'—'}</strong></div>
                              <div>Accuracy: <strong>{r.accuracy!=null?`${(r.accuracy*100).toFixed(1)}%`:'—'}</strong></div>
                            </div>
                          </div>
                        )
                      })}
                      {run.results.comparison && (
                        <div style={{padding:12,borderRadius:9,background:'rgba(52,211,153,.06)',border:'1px solid rgba(52,211,153,.2)'}}>
                          <div style={{fontSize:11,fontWeight:800,color:'var(--green)',letterSpacing:'.07em',marginBottom:8}}>WINNER</div>
                          <div style={{display:'flex',flexDirection:'column',gap:5,fontSize:12.5}}>
                            <div>Latency: <strong>Prompt {run.results.comparison.winner_latency?.toUpperCase()}</strong></div>
                            <div>Cost: <strong>Prompt {run.results.comparison.winner_cost?.toUpperCase()}</strong></div>
                            {run.results.comparison.winner_accuracy && (
                              <div>Accuracy: <strong>Prompt {run.results.comparison.winner_accuracy?.toUpperCase()}</strong></div>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </>
  )
}
