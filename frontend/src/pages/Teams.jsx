import React, { useEffect, useState, useCallback } from 'react'
import { cp } from '../api'
import { MOCK_TEAMS } from '../mock'

/* ── helpers ── */
const policyColor = { cheapest:'var(--cyan)', fastest:'var(--gold)', best_quality:'var(--green)' }
const policyChip  = { cheapest:'c-cyan', fastest:'c-gold', best_quality:'c-green' }

function Msg({ msg }) {
  if (!msg.text) return null
  const ok = msg.type === 'ok'
  return (
    <div style={{
      padding:'10px 14px', borderRadius:9, fontSize:12.5, wordBreak:'break-all',
      marginTop:12,
      background: ok ? 'rgba(52,211,153,.08)' : 'rgba(255,61,74,.08)',
      border: `1px solid ${ok ? 'rgba(52,211,153,.25)' : 'rgba(255,61,74,.25)'}`,
      color: ok ? 'var(--green)' : '#ff7a85',
    }}>
      {ok ? '✓ ' : '✗ '}{msg.text}
    </div>
  )
}

function BudgetBar({ used, budget, label }) {
  if (!budget) return <span style={{color:'var(--tx3)'}}>—</span>
  const pct = Math.min(100, (used / budget) * 100)
  const color = pct > 90 ? 'var(--red)' : pct > 70 ? 'var(--gold)' : 'var(--green)'
  return (
    <div style={{minWidth:120}}>
      <div style={{display:'flex',justifyContent:'space-between',fontSize:11,marginBottom:3}}>
        <span style={{color:'var(--tx2)'}}>{label}</span>
        <span style={{color,fontWeight:600}}>{pct.toFixed(0)}%</span>
      </div>
      <div className="lat-bar">
        <div className="lat-fill" style={{width:`${pct}%`,
          background: pct>90 ? 'var(--red)' : pct>70 ? 'var(--gold)' : 'var(--green)'}} />
      </div>
      <div style={{fontSize:10.5,color:'var(--tx3)',marginTop:2}}>
        ₹{parseFloat(used||0).toFixed(2)} / ₹{budget}
      </div>
    </div>
  )
}

/* ══ Main component ══════════════════════════════════════════════════════════ */
export default function Teams() {
  const [teams,   setTeams]   = useState([])
  const [loading, setLoading] = useState(false)
  const [isMock,  setIsMock]  = useState(false)
  const [selected, setSelected] = useState(null)   // expanded team id
  const [detail,  setDetail]  = useState({})       // { [teamId]: { keys, usage } }
  const [createMsg, setCreateMsg] = useState({ text:'', type:'' })
  const [editMsg,   setEditMsg]   = useState({ text:'', type:'' })
  const [keyMsg,    setKeyMsg]    = useState({ text:'', type:'' })

  /* Create form */
  const [form, setForm] = useState({
    name:'', routing_policy:'cheapest', budget_inr:'', rpm:60, blocked_topics:''
  })

  /* Edit form — populated when a row expands */
  const [editForm, setEditForm] = useState({
    routing_policy:'cheapest', budget_inr:'', budget_tokens:'', blocked_topics:''
  })

  /* ── Load teams list ── */
  const load = useCallback(() => {
    setLoading(true)
    cp.get('/teams')
      .then(r => { setTeams(r.data.teams||[]); setIsMock(false) })
      .catch(() => { setTeams(MOCK_TEAMS.teams); setIsMock(true) })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  /* ── Expand team row — load keys + usage ── */
  const expand = async (team) => {
    if (selected === team.id) { setSelected(null); return }
    setSelected(team.id)
    setEditForm({
      routing_policy: team.routing_policy || 'cheapest',
      budget_inr:     team.budget_inr     || '',
      budget_tokens:  team.budget_tokens  || '',
      blocked_topics: (team.blocked_topics||[]).join(', '),
    })
    if (isMock) return  // no real calls in demo mode

    try {
      const [keysRes, usageRes] = await Promise.all([
        cp.get(`/teams/${team.id}/keys`),
        cp.get(`/teams/${team.id}/usage`),
      ])
      setDetail(d => ({
        ...d,
        [team.id]: {
          keys:  keysRes.data.keys  || [],
          usage: usageRes.data.usage_by_provider || [],
        }
      }))
    } catch { /* backend offline */ }
  }

  /* ── Create team ── */
  const create = async () => {
    if (!form.name.trim()) { setCreateMsg({text:'Team name is required',type:'error'}); return }
    try {
      const r = await cp.post('/teams', {
        name: form.name.trim(),
        routing_policy: form.routing_policy,
        rpm:  parseInt(form.rpm)||60,
        budget_inr:     form.budget_inr ? parseFloat(form.budget_inr) : undefined,
        blocked_topics: form.blocked_topics
          ? form.blocked_topics.split(',').map(s=>s.trim()).filter(Boolean)
          : [],
      })
      setCreateMsg({ text:`Team created! API Key — copy now:\n${r.data.api_key}`, type:'ok' })
      setForm({ name:'', routing_policy:'cheapest', budget_inr:'', rpm:60, blocked_topics:'' })
      load()
    } catch(e) {
      setCreateMsg({ text: e.response?.data?.detail||e.message, type:'error' })
    }
  }

  /* ── Update team ── */
  const update = async (teamId) => {
    const payload = {}
    if (editForm.routing_policy) payload.routing_policy = editForm.routing_policy
    if (editForm.budget_inr !== '')     payload.budget_inr     = parseFloat(editForm.budget_inr)||null
    if (editForm.budget_tokens !== '')  payload.budget_tokens  = parseInt(editForm.budget_tokens)||null
    payload.blocked_topics = editForm.blocked_topics
      ? editForm.blocked_topics.split(',').map(s=>s.trim()).filter(Boolean)
      : []
    try {
      await cp.patch(`/teams/${teamId}`, payload)
      setEditMsg({ text:'Team updated successfully', type:'ok' })
      load()
    } catch(e) {
      setEditMsg({ text: e.response?.data?.detail||e.message, type:'error' })
    }
  }

  /* ── Add key ── */
  const addKey = async (teamId) => {
    try {
      const r = await cp.post(`/teams/${teamId}/keys`)
      setKeyMsg({ text:`New API Key — copy now: ${r.data.api_key}`, type:'ok' })
      // reload keys for this team
      const keysRes = await cp.get(`/teams/${teamId}/keys`)
      setDetail(d => ({ ...d, [teamId]: { ...d[teamId], keys: keysRes.data.keys||[] } }))
    } catch(e) {
      setKeyMsg({ text: e.response?.data?.detail||e.message, type:'error' })
    }
  }

  /* ── Revoke key ── */
  const revokeKey = async (teamId, keyId) => {
    try {
      await cp.delete(`/teams/${teamId}/keys/${keyId}`)
      const keysRes = await cp.get(`/teams/${teamId}/keys`)
      setDetail(d => ({ ...d, [teamId]: { ...d[teamId], keys: keysRes.data.keys||[] } }))
    } catch(e) {
      setKeyMsg({ text: e.response?.data?.detail||e.message, type:'error' })
    }
  }

  const sf = (k,v) => setForm(f=>({...f,[k]:v}))
  const ef = (k,v) => setEditForm(f=>({...f,[k]:v}))

  return (
    <>
      <div className="ph">
        <div>
          <div className="ph-title">Admin UI — Teams &amp; Keys</div>
          <div className="ph-sub">Create teams · manage budgets · rotate API keys · set routing policies</div>
        </div>
        <div style={{display:'flex',gap:8,alignItems:'center'}}>
          {isMock && <span className="demo-pill">⚡ Demo data</span>}
          <button className="btn btn-ghost btn-sm" onClick={load}>
            {loading ? <span className="spin"/> : '↻ Refresh'}
          </button>
        </div>
      </div>

      <div className="pb">

        {/* ══ Create + policy legend ══════════════════════════════════════════ */}
        <div style={{display:'grid',gridTemplateColumns:'1fr 300px',gap:16,marginBottom:20}}>

          {/* Create form */}
          <div className="card">
            <div className="card-h">Create New Team</div>
            <div className="card-b">
              <div style={{display:'grid',gridTemplateColumns:'1fr 1fr 1fr',gap:12,marginBottom:12}}>
                <div className="field" style={{margin:0}}>
                  <label className="lbl">Team Name *</label>
                  <input className="inp" placeholder="e.g. search-team"
                    value={form.name} onChange={e=>sf('name',e.target.value)}
                    onKeyDown={e=>e.key==='Enter'&&create()}/>
                </div>
                <div className="field" style={{margin:0}}>
                  <label className="lbl">Routing Policy</label>
                  <select className="sel" value={form.routing_policy} onChange={e=>sf('routing_policy',e.target.value)}>
                    <option value="cheapest">Cheapest</option>
                    <option value="fastest">Fastest</option>
                    <option value="best_quality">Best Quality</option>
                  </select>
                </div>
                <div className="field" style={{margin:0}}>
                  <label className="lbl">RPM Limit</label>
                  <input className="inp" type="number" value={form.rpm} onChange={e=>sf('rpm',e.target.value)}/>
                </div>
              </div>
              <div style={{display:'grid',gridTemplateColumns:'1fr 1fr',gap:12,marginBottom:14}}>
                <div className="field" style={{margin:0}}>
                  <label className="lbl">Budget (₹)</label>
                  <input className="inp" type="number" placeholder="e.g. 500 — leave blank for unlimited"
                    value={form.budget_inr} onChange={e=>sf('budget_inr',e.target.value)}/>
                </div>
                <div className="field" style={{margin:0}}>
                  <label className="lbl">Blocked Topics (comma-separated)</label>
                  <input className="inp" placeholder="violence, adult, gambling"
                    value={form.blocked_topics} onChange={e=>sf('blocked_topics',e.target.value)}/>
                </div>
              </div>
              <button className="btn btn-red" onClick={create}>+ Create Team</button>
              <Msg msg={createMsg}/>
            </div>
          </div>

          {/* Policy cards */}
          <div className="card">
            <div className="card-h">Routing Policies</div>
            <div className="card-b" style={{display:'flex',flexDirection:'column',gap:9}}>
              {[
                { name:'cheapest',    label:'Cheapest', color:'var(--cyan)',  desc:'Lowest cost/token' },
                { name:'fastest',     label:'Fastest',  color:'var(--gold)',  desc:'Lowest latency' },
                { name:'best_quality',label:'Best Quality',color:'var(--green)',desc:'Highest model quality' },
              ].map(p=>(
                <div key={p.name} style={{
                  padding:'9px 11px',borderRadius:9,
                  background:'rgba(0,0,0,.2)',border:'1px solid var(--border)',
                  display:'flex',alignItems:'center',gap:10,
                }}>
                  <div style={{width:8,height:8,borderRadius:'50%',
                    background:p.color,boxShadow:`0 0 7px ${p.color}`,flexShrink:0}}/>
                  <div>
                    <div style={{fontWeight:700,fontSize:12,color:p.color}}>{p.label}</div>
                    <div style={{fontSize:11,color:'var(--tx3)'}}>{p.desc}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* ══ Teams table with expandable rows ═══════════════════════════════ */}
        <div className="card">
          <div className="card-h">All Teams</div>
          <div className="card-b-p0">
            <table className="tbl">
              <thead>
                <tr>
                  <th style={{width:28}}></th>
                  <th>Name</th>
                  <th>Routing</th>
                  <th>Budget</th>
                  <th>RPM</th>
                  <th>Blocked Topics</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {teams.length===0 && !loading && (
                  <tr><td colSpan={7} style={{textAlign:'center',color:'var(--tx3)',padding:'36px'}}>
                    No teams yet — create one above
                  </td></tr>
                )}

                {teams.map(team => {
                  const isOpen = selected === team.id
                  const teamDetail = detail[team.id] || {}
                  const color = policyColor[team.routing_policy] || 'var(--tx2)'

                  return (
                    <React.Fragment key={team.id}>
                      {/* ── Summary row ── */}
                      <tr onClick={()=>expand(team)} style={{cursor:'pointer'}}>
                        <td style={{textAlign:'center',color:'var(--tx3)',fontSize:13}}>
                          {isOpen ? '▾' : '▸'}
                        </td>
                        <td>
                          <div style={{display:'flex',alignItems:'center',gap:8}}>
                            <div style={{width:8,height:8,borderRadius:'50%',background:color,
                              boxShadow:`0 0 6px ${color}`,flexShrink:0}}/>
                            <span style={{fontWeight:700}}>{team.name}</span>
                          </div>
                        </td>
                        <td>
                          <span className={`chip ${policyChip[team.routing_policy]||'c-gray'}`}>
                            {team.routing_policy}
                          </span>
                        </td>
                        <td>
                          <BudgetBar
                            used={teamDetail.usage?.reduce((s,u)=>s+parseFloat(u.cost_inr||0),0)||0}
                            budget={team.budget_inr}
                            label="INR"
                          />
                        </td>
                        <td style={{color:'var(--tx2)',fontSize:12}}>
                          {teamDetail.keys?.[0]?.rpm_limit || '—'}
                        </td>
                        <td style={{fontSize:11.5}}>
                          {(team.blocked_topics||[]).length
                            ? (team.blocked_topics||[]).map(b=>(
                                <span key={b} className="chip c-red" style={{marginRight:3,fontSize:10}}>{b}</span>
                              ))
                            : <span style={{color:'var(--tx3)'}}>—</span>}
                        </td>
                        <td style={{color:'var(--tx3)',fontSize:11.5}}>
                          {team.created_at ? new Date(team.created_at).toLocaleString() : '—'}
                        </td>
                      </tr>

                      {/* ── Detail panel ── */}
                      {isOpen && (
                        <tr className="detail-row">
                          <td colSpan={7} style={{padding:'0 0 2px 0'}}>
                            <div style={{padding:'18px 24px',display:'grid',gridTemplateColumns:'1fr 1fr 1fr',gap:18}}>

                              {/* ── Edit team ── */}
                              <div>
                                <div style={{fontSize:11,fontWeight:800,color:'var(--red)',letterSpacing:'.07em',marginBottom:12}}>
                                  EDIT TEAM
                                </div>
                                <div className="field">
                                  <label className="lbl">Routing Policy</label>
                                  <select className="sel" value={editForm.routing_policy}
                                    onChange={e=>ef('routing_policy',e.target.value)}>
                                    <option value="cheapest">Cheapest</option>
                                    <option value="fastest">Fastest</option>
                                    <option value="best_quality">Best Quality</option>
                                  </select>
                                </div>
                                <div className="field">
                                  <label className="lbl">Budget (₹)</label>
                                  <input className="inp" type="number" placeholder="Leave blank = unlimited"
                                    value={editForm.budget_inr}
                                    onChange={e=>ef('budget_inr',e.target.value)}/>
                                </div>
                                <div className="field">
                                  <label className="lbl">Budget (tokens)</label>
                                  <input className="inp" type="number" placeholder="Leave blank = unlimited"
                                    value={editForm.budget_tokens}
                                    onChange={e=>ef('budget_tokens',e.target.value)}/>
                                </div>
                                <div className="field">
                                  <label className="lbl">Blocked Topics</label>
                                  <input className="inp" placeholder="violence, adult"
                                    value={editForm.blocked_topics}
                                    onChange={e=>ef('blocked_topics',e.target.value)}/>
                                </div>
                                <button className="btn btn-red btn-sm" onClick={()=>update(team.id)}>
                                  Save Changes
                                </button>
                                <Msg msg={editMsg}/>
                              </div>

                              {/* ── API Keys ── */}
                              <div>
                                <div style={{fontSize:11,fontWeight:800,color:'var(--cyan)',letterSpacing:'.07em',marginBottom:12,display:'flex',alignItems:'center',justifyContent:'space-between'}}>
                                  <span>API KEYS</span>
                                  <button className="btn btn-ghost btn-sm" style={{fontSize:10}}
                                    onClick={()=>addKey(team.id)}>
                                    + New Key
                                  </button>
                                </div>
                                <Msg msg={keyMsg}/>
                                {isMock ? (
                                  <div style={{fontSize:12,color:'var(--tx3)',marginTop:8}}>
                                    Start backend to manage keys
                                  </div>
                                ) : (teamDetail.keys||[]).length === 0 ? (
                                  <div style={{fontSize:12,color:'var(--tx3)'}}>No keys yet</div>
                                ) : (
                                  <div style={{display:'flex',flexDirection:'column',gap:7}}>
                                    {(teamDetail.keys||[]).map(k=>(
                                      <div key={k.id} style={{
                                        padding:'9px 11px',borderRadius:9,
                                        background:'rgba(0,0,0,.25)',border:'1px solid var(--border)',
                                        display:'flex',alignItems:'center',justifyContent:'space-between',
                                      }}>
                                        <div>
                                          <div style={{fontSize:11,fontFamily:'JetBrains Mono',
                                            color:'var(--tx2)'}}>
                                            {k.id.slice(0,16)}…
                                          </div>
                                          <div style={{fontSize:10.5,color:'var(--tx3)',marginTop:2}}>
                                            RPM: {k.rpm_limit} ·{' '}
                                            <span style={{color: k.is_active?'var(--green)':'var(--red)'}}>
                                              {k.is_active ? '● active' : '● revoked'}
                                            </span>
                                          </div>
                                        </div>
                                        {k.is_active && (
                                          <button
                                            className="btn btn-ghost btn-sm"
                                            style={{fontSize:10,color:'#ff7a85',borderColor:'rgba(255,61,74,.25)'}}
                                            onClick={()=>revokeKey(team.id,k.id)}>
                                            Revoke
                                          </button>
                                        )}
                                      </div>
                                    ))}
                                  </div>
                                )}
                              </div>

                              {/* ── Usage by provider ── */}
                              <div>
                                <div style={{fontSize:11,fontWeight:800,color:'var(--gold)',letterSpacing:'.07em',marginBottom:12}}>
                                  USAGE BY PROVIDER
                                </div>
                                {isMock ? (
                                  <div style={{fontSize:12,color:'var(--tx3)'}}>Start backend to see usage</div>
                                ) : (teamDetail.usage||[]).length === 0 ? (
                                  <div style={{fontSize:12,color:'var(--tx3)'}}>No usage yet</div>
                                ) : (
                                  <div style={{display:'flex',flexDirection:'column',gap:9}}>
                                    {(teamDetail.usage||[]).map(u=>(
                                      <div key={u.provider} style={{
                                        padding:'10px 12px',borderRadius:9,
                                        background:'rgba(0,0,0,.2)',border:'1px solid var(--border)',
                                      }}>
                                        <div style={{display:'flex',justifyContent:'space-between',marginBottom:6}}>
                                          <span style={{fontWeight:700,fontSize:12}}>{u.provider}</span>
                                          <span style={{fontSize:11,fontFamily:'JetBrains Mono',color:'var(--gold)'}}>
                                            ₹{parseFloat(u.cost_inr||0).toFixed(4)}
                                          </span>
                                        </div>
                                        <div style={{display:'flex',gap:12,fontSize:11,color:'var(--tx3)'}}>
                                          <span>↑ {u.prompt_tokens||0} prompt</span>
                                          <span>↓ {u.completion_tokens||0} completion</span>
                                        </div>
                                      </div>
                                    ))}
                                    <div style={{
                                      padding:'8px 12px',borderRadius:9,
                                      background:'rgba(255,61,74,.06)',border:'1px solid rgba(255,61,74,.15)',
                                      display:'flex',justifyContent:'space-between',
                                      fontSize:12,fontWeight:700,
                                    }}>
                                      <span>Total</span>
                                      <span style={{color:'var(--red)'}}>
                                        ₹{(teamDetail.usage||[])
                                            .reduce((s,u)=>s+parseFloat(u.cost_inr||0),0)
                                            .toFixed(4)}
                                      </span>
                                    </div>
                                    {team.budget_inr && (
                                      <BudgetBar
                                        used={(teamDetail.usage||[]).reduce((s,u)=>s+parseFloat(u.cost_inr||0),0)}
                                        budget={team.budget_inr}
                                        label="Budget used"
                                      />
                                    )}
                                  </div>
                                )}
                              </div>

                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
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
