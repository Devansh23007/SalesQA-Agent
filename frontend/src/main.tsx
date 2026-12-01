import React, { FormEvent, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import './app.css'
import './review.css'
import './review_accessibility.css'
import './review_extras.css'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1'
type User = { id: string; email: string; full_name: string; role: string }
type CallRow = { id: string; source_type: string; created_at: string; processing_status?: string | null }
type Metric = { calls_received: number; calls_processed: number; audits_awaiting_review: number; average_approved_score: number | null; approved_audits: number }

function FlagList({ flags, canReview, onDecision, disabled }: { flags: any[]; canReview: boolean; onDecision: (id: string, decision: string) => void; disabled: boolean }) {
  if (!flags?.length) return null
  return <section className="flag-list"><h4>Potential compliance flags</h4>{flags.map(flag => <div className="flag-row" key={flag.flag_id}><span className="flag-pill">Potential · {flag.severity}</span><p>{flag.evidence?.description} {flag.evidence?.required_phrase && <strong>Required wording: “{flag.evidence.required_phrase}”</strong>}</p><small>Status: {flag.status}{flag.reviewer_note ? ` · ${flag.reviewer_note}` : ''}</small>{canReview && flag.status === 'potential' && <div className="review-actions"><button disabled={disabled} className="secondary-button" onClick={() => onDecision(flag.flag_id, 'confirmed')}>Confirm</button><button disabled={disabled} className="secondary-button" onClick={() => onDecision(flag.flag_id, 'dismissed')}>Dismiss</button></div>}</div>)}</section>
}

function ScoreEditor({ audit, onSave, disabled }: { audit: any; onSave: (id: string, changes: any[]) => void; disabled: boolean }) {
  const [scores, setScores] = useState<Record<string, string>>({})
  const editable = (audit.result?.criteria ?? []).filter((criterion: any) => criterion.status === 'assessed' && criterion.evidence?.length)
  if (audit.status !== 'draft' || !editable.length) return null
  return <div className="score-editor"><strong>Adjust assessed scores</strong>{editable.map((criterion: any) => <label key={criterion.criterion_id}>{criterion.name}<span><input type="number" min="0" max={criterion.maximum} step="0.5" value={scores[criterion.criterion_id] ?? criterion.score} onChange={e => setScores({ ...scores, [criterion.criterion_id]: e.target.value })} /><small> / {criterion.maximum}</small></span></label>)}<button className="secondary-button" disabled={disabled} onClick={() => onSave(audit.audit_id, editable.map((criterion: any) => ({ criterion_id: criterion.criterion_id, score: Number(scores[criterion.criterion_id] ?? criterion.score) })))}>Save score changes</button></div>
}

function AuditExtras({ audit }: { audit: any }) {
  const feedback = audit.feedback ?? {}
  return <section className="audit-extras">{audit.sources?.length > 0 && <div><h4>Approved knowledge sources</h4>{audit.sources.map((source: any, index: number) => <p className="source-line" key={`${source.document_id}-${index}`}>{source.document_name} · v{source.version}{source.page ? ` · page ${source.page}` : ''}</p>)}</div>}{(feedback.strengths?.length > 0 || feedback.improvements?.length > 0) && <div><h4>Coaching feedback</h4>{feedback.strengths?.map((item: any, index: number) => <p className="feedback-line" key={`s-${index}`}><strong>Strength · {item.criterion}:</strong> {item.observed_behavior}</p>)}{feedback.improvements?.map((item: any, index: number) => <p className="feedback-line" key={`i-${index}`}><strong>Opportunity · {item.criterion}:</strong> {item.next_action}</p>)}</div>}</section>
}

function App() {
  const [token, setToken] = useState(localStorage.getItem('salesqa_token') ?? '')
  const [user, setUser] = useState<User | null>(null)
  const [view, setView] = useState('Overview')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [calls, setCalls] = useState<CallRow[]>([])
  const [metrics, setMetrics] = useState<Metric | null>(null)
  const [selectedCall, setSelectedCall] = useState<CallRow | null>(null)
  const [transcript, setTranscript] = useState<any>(null)
  const [audits, setAudits] = useState<any[]>([])
  const [scorecards, setScorecards] = useState<any[]>([])
  const [documents, setDocuments] = useState<any[]>([])
  const [reportStart, setReportStart] = useState('')
  const [reportEnd, setReportEnd] = useState('')
  const [tab, setTab] = useState<'transcript' | 'audio'>('transcript')
  const [audioUrl, setAudioUrl] = useState('')
  const [processingStatus, setProcessingStatus] = useState<any>(null)
  const audioRef = useRef<HTMLAudioElement>(null)

  async function request(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers)
    if (token) headers.set('Authorization', `Bearer ${token}`)
    const response = await fetch(`${API}${path}`, { ...init, headers })
    if (!response.ok) {
      let message = `Request failed (${response.status})`
      try { const body = await response.json(); message = body.detail ?? body.error?.message ?? message } catch { /* response has no JSON body */ }
      throw new Error(message)
    }
    return response.status === 204 ? null : response.json()
  }

  async function refresh() {
    setError('')
    try {
      const [callRows, metricRows, cardRows] = await Promise.all([
        request('/calls?limit=100'), request('/analytics/team'), request('/scorecards'),
      ])
      setCalls(callRows)
      setMetrics(metricRows)
      setScorecards(cardRows)
    } catch (e) { setError((e as Error).message) }
  }

  useEffect(() => {
    if (!token) return
    request('/auth/me').then((data: User) => { setUser(data); refresh() }).catch(() => {
      localStorage.removeItem('salesqa_token'); setToken(''); setUser(null)
    })
  }, [token])

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const form = new FormData(event.currentTarget)
    const body = new URLSearchParams({ username: String(form.get('email')), password: String(form.get('password')) })
    try {
      const response = await fetch(`${API}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body })
      if (!response.ok) throw new Error('Email or password was not accepted')
      const data = await response.json(); localStorage.setItem('salesqa_token', data.access_token); setToken(data.access_token)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  function logout() { localStorage.removeItem('salesqa_token'); setToken(''); setUser(null); setView('Overview') }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    const form = new FormData(event.currentTarget)
    try {
      const file = form.get('file') as File
      const route = tab === 'audio' ? '/calls/audio' : '/calls/transcripts'
      const data = await request(route, { method: 'POST', body: formDataWithFile(file) })
      setNotice(tab === 'audio' ? `Call uploaded. Transcription job ${data.job_id} is ${data.status}.` : `Transcript imported as call ${data.call_id}.`)
      await refresh()
      if (tab === 'transcript' && scorecards.length) {
        const audit = await request(`/calls/${data.call_id}/audit?scorecard_id=${encodeURIComponent(scorecards[0].scorecard_id)}`, { method: 'POST' })
        setNotice(`Draft audit ${audit.audit_id} created. Review it in Calls.`)
      }
      setView('Calls')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  function formDataWithFile(file: File) { const data = new FormData(); data.append('file', file); return data }

  async function openCall(call: CallRow) {
    setSelectedCall(call); setError(''); setView('Call review')
    try {
      const [detail, history] = await Promise.all([request(`/calls/${call.id}`), request(`/calls/${call.id}/audits`)] )
      const withFlags = await Promise.all(history.map(async (audit: any) => ({ ...audit, flags: await request(`/audits/${audit.audit_id}/flags`) })))
      setTranscript(detail.transcript); setAudits(withFlags)
      setProcessingStatus(detail.processing_status)
      if (audioUrl) URL.revokeObjectURL(audioUrl)
      if (call.source_type === 'audio') {
        const response = await fetch(`${API}/calls/${call.id}/audio`, { headers: { Authorization: `Bearer ${token}` } })
        if (!response.ok) throw new Error('Audio could not be loaded')
        setAudioUrl(URL.createObjectURL(await response.blob()))
      } else setAudioUrl('')
    } catch (e) { setError((e as Error).message) }
  }

  async function loadKnowledge() {
    try { setDocuments(await request('/knowledge/documents')) } catch (e) { setError((e as Error).message) }
  }

  async function uploadKnowledge(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const formElement = event.currentTarget
    const form = new FormData(event.currentTarget)
    try { const data = await request('/knowledge/documents', { method: 'POST', body: form }); setNotice(`${data.name} uploaded for approval.`); formElement.reset(); await loadKnowledge() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function approveDocument(id: string) {
    setBusy(true); setError('')
    try { const data = await request(`/knowledge/documents/${id}/approve`, { method: 'POST' }); setNotice(`Indexed ${data.chunks_indexed} chunks.`); await loadKnowledge() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function createAudit(call: CallRow) {
    if (!scorecards.length) { setError('Ask an administrator to create a scorecard first.'); return }
    setBusy(true); setError('')
    try { await request(`/calls/${call.id}/audit?scorecard_id=${encodeURIComponent(scorecards[0].scorecard_id)}`, { method: 'POST' }); await openCall(call); setNotice('Draft audit created.') }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function review(auditId: string, decision: string, changes: any[] = []) {
    setBusy(true); setError('')
    try { await request(`/audits/${auditId}/review`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, note: 'Reviewed in SalesQA workspace', changes }) }); await openCall(selectedCall!); setNotice(`Audit ${decision === 'approve' ? 'approved' : 'saved'}.`) }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function reviewFlag(flagId: string, decision: string) {
    setBusy(true); setError('')
    try { await request(`/compliance/flags/${flagId}?decision=${decision}&note=${encodeURIComponent('Reviewed by QA analyst')}`, { method: 'PATCH' }); if (selectedCall) await openCall(selectedCall) }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function retryTranscription() {
    if (!processingStatus?.job_id) return
    setBusy(true); setError('')
    try { await request(`/jobs/${processingStatus.job_id}/retry`, { method: 'POST' }); if (selectedCall) await openCall(selectedCall); setNotice('Transcription was queued again.') }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function downloadReport(format: 'pdf' | 'xlsx') {
    setBusy(true); setError('')
    const query = new URLSearchParams()
    if (reportStart) query.set('start_date', reportStart)
    if (reportEnd) query.set('end_date', reportEnd)
    try {
      const response = await fetch(`${API}/analytics/reports/audits.${format}?${query}`, { headers: { Authorization: `Bearer ${token}` } })
      if (!response.ok) throw new Error('Report export failed')
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement('a'); link.href = url; link.download = `salesqa-approved-audits.${format}`; link.click(); URL.revokeObjectURL(url)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  if (!token || !user) return <main className="login-page"><form className="login-card" onSubmit={login}><div className="brand login-brand"><span className="brand-mark">SQ</span><span>SalesQA<span className="brand-light"> AI</span></span></div><span className="welcome-tag">QUALITY WORKSPACE</span><h1>Welcome back</h1><p>Sign in to review calls and coaching.</p><label>Email<input required name="email" type="email" autoComplete="username" /></label><label>Password<input required name="password" type="password" autoComplete="current-password" /></label>{error && <div className="alert error">{error}</div>}<button className="primary-button login-submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button><small>Local demo account is created with the backend admin command.</small></form></main>

  const nav = user.role === 'sales_manager' ? ['Overview', 'Calls', 'Analytics', 'Reports'] : ['Overview', 'Calls', 'Call Audits', 'Representatives', 'Teams', 'Knowledge Base', 'Analytics', 'Reports', 'Settings']
  return <main className="shell">
    <aside className="sidebar"><div className="brand"><span className="brand-mark">SQ</span><span>SalesQA<span className="brand-light"> AI</span></span></div><p className="nav-label">WORKSPACE</p><nav>{nav.map((item, index) => <a href="#" onClick={e => { e.preventDefault(); setView(item); setError(''); if (item === 'Knowledge Base') loadKnowledge(); if (item === 'Overview' || item === 'Analytics') refresh() }} className={view === item ? 'active' : ''} key={item}><span className="nav-icon">{['◫','◷','✓','♙','♧','▤','▥','▧','⚙'][index]}</span>{item}</a>)}</nav><div className="sidebar-bottom"><div className="avatar">{user.full_name.slice(0,2).toUpperCase()}</div><div><strong>{user.full_name}</strong><small>{user.role.replace('_',' ')}</small></div><button className="dots" aria-label="Sign out" onClick={logout}>↪</button></div></aside>
    <section className="main-area"><header className="topbar"><div><span className="eyebrow">WORKSPACE / {view.toUpperCase()}</span><h1>{view}</h1></div><div className="top-actions">{user.role !== 'sales_manager' && <button className="primary-button" onClick={() => { setView('Upload a call'); setNotice(''); setError('') }}>＋ <span>Upload a call</span></button>}<div className="user-chip"><div className="user-avatar">{user.full_name[0]}</div><span>{user.full_name}</span></div></div></header>
      <div className="content">{error && <div className="alert error" role="alert">{error}</div>}{notice && <div className="alert success" role="status">{notice}<button onClick={() => setNotice('')} aria-label="Dismiss">×</button></div>}
        {(view === 'Overview' || view === 'Analytics') && <><section className="welcome"><div><span className="welcome-tag">SALES QUALITY INTELLIGENCE</span><h2>Good morning, {user.full_name.split(' ')[0]}</h2><p>Your call quality workspace is ready. Upload a call transcript to begin a review.</p><button className="primary-button" onClick={() => setView('Upload a call')}>＋ <span>Upload a call</span></button></div><div className="welcome-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="art-core">✳</div><div className="art-dot dot-a"/><div className="art-dot dot-b"/><div className="art-dot dot-c"/></div></section><section className="section-heading"><div><h3>Quality snapshot</h3><p>Based on approved audits</p></div><button className="date-filter" onClick={refresh}>◷ <span>Refresh metrics</span></button></section><section className="kpi-grid">{[['Calls received', metrics?.calls_received ?? 0, '↗', 'Since the start'],['Processed', metrics?.calls_processed ?? 0, '◷', 'Ready for review'],['Awaiting review', metrics?.audits_awaiting_review ?? 0, '◉', 'AI drafts'],['Avg. QA score', metrics?.average_approved_score == null ? '—' : `${metrics.average_approved_score}%`, '◎', `${metrics?.approved_audits ?? 0} approved audits`]].map(([name,value,icon,caption])=><article className="kpi-card" key={String(name)}><div className="kpi-top"><span>{name}</span><span className="kpi-icon">{icon}</span></div><strong>{value}</strong><small>{caption}</small></article>)}</section><section className="lower-grid"><article className="panel trend-panel"><div className="panel-heading"><div><h3>Quality score trend</h3><p>Approved audit totals for the selected range</p></div></div><div className="empty-chart"><div className="chart-grid"><span/><span/><span/><span/></div><div className="chart-empty-icon">⌁</div><strong>{metrics?.approved_audits ? `${metrics.approved_audits} approved audits` : 'No score data yet'}</strong><p>{metrics?.average_approved_score == null ? 'Approved audits will appear here.' : `Average approved score: ${metrics.average_approved_score}%`}</p></div></article><article className="panel activity-panel"><div className="panel-heading"><div><h3>Recent calls</h3><p>Latest uploaded conversations</p></div><button className="more-button" onClick={() => setView('Calls')}>View</button></div><div className="empty-activity"><span className="activity-icon">◷</span><strong>{calls.length ? `${calls.length} calls in your workspace` : 'Nothing to show yet'}</strong><button className="text-button" onClick={() => setView('Calls')}>Open call list</button></div></article></section></>}

        {view === 'Upload a call' && <section className="panel form-panel"><h2>Upload a call</h2><p>Transcript and audio uploads enter the same canonical call pipeline.</p><div className="tab-row"><button className={tab === 'transcript' ? 'selected' : ''} onClick={() => setTab('transcript')}>Upload transcript</button><button className={tab === 'audio' ? 'selected' : ''} onClick={() => setTab('audio')}>Upload audio</button></div><form onSubmit={upload} className="stack-form"><label>Choose a {tab === 'audio' ? 'WAV, MP3, or M4A' : 'TXT, CSV, or JSON'} file<input name="file" type="file" required accept={tab === 'audio' ? '.wav,.mp3,.m4a,audio/*' : '.txt,.csv,.json,text/plain,text/csv,application/json'} /></label>{tab === 'transcript' && <small>TXT uses “Speaker: text” per line. CSV requires speaker,text and optional start,end columns. Timestamps and roles are never invented.</small>}{tab === 'audio' && <small>Audio jobs run asynchronously. Speaker identities remain unknown until reviewed.</small>}<button className="primary-button" disabled={busy}>{busy ? 'Uploading…' : 'Start processing'}</button></form></section>}

        {(view === 'Calls' || view === 'Call Audits') && <section className="panel table-panel"><div className="panel-heading"><div><h3>Calls</h3><p>{calls.length} call records</p></div>{user.role !== 'sales_manager' && <button className="primary-button" onClick={() => setView('Upload a call')}>＋ Upload</button>}</div>{calls.length ? <div className="table-scroll"><table><thead><tr><th>Call ID</th><th>Input</th><th>Processing</th><th>Uploaded</th><th>Action</th></tr></thead><tbody>{calls.map(call => <tr key={call.id}><td className="mono">{call.id.slice(0,8)}…</td><td>{call.source_type}</td><td>{call.processing_status ?? 'Ready'}</td><td>{new Date(call.created_at).toLocaleString()}</td><td><button className="text-button" onClick={() => openCall(call)}>Review</button>{user.role !== 'sales_manager' && <button className="text-button" onClick={() => createAudit(call)}>Run audit</button>}</td></tr>)}</tbody></table></div> : <div className="empty-state"><strong>No calls yet</strong><p>Upload a transcript or audio recording to start a review.</p>{user.role !== 'sales_manager' && <button className="primary-button" onClick={() => setView('Upload a call')}>Upload a call</button>}</div>}</section>}

        {view === 'Call review' && selectedCall && <><section className="panel review-head"><div><span className="eyebrow">CALL / {selectedCall.source_type.toUpperCase()}</span><h2>Call {selectedCall.id.slice(0,8)}</h2>{processingStatus && <p className="processing-note">Processing: {processingStatus.stage} · {processingStatus.status}{processingStatus.error ? ` · ${processingStatus.error}` : ''}</p>}</div><button className="date-filter" onClick={() => setView('Calls')}>Back to calls</button></section>{processingStatus?.status === 'failed' && user.role !== 'sales_manager' && <div className="alert error">Transcription failed. <button onClick={retryTranscription} disabled={busy}>Retry</button></div>}{selectedCall.source_type === 'audio' && <section className="panel audio-panel"><h3>Call recording</h3>{audioUrl ? <audio ref={audioRef} controls src={audioUrl}>Audio playback is not supported in this browser.</audio> : <p>Audio is still processing or unavailable.</p>}</section>}<section className="review-grid"><article className="panel transcript-panel"><div className="panel-heading"><div><h3>Transcript</h3><p>Speaker role and timestamps are shown only when available.</p></div></div>{transcript?.segments?.length ? transcript.segments.map((segment: any) => <button type="button" className="transcript-segment" key={segment.segment_id} onClick={() => { if (audioRef.current && segment.start_seconds != null) { audioRef.current.currentTime = segment.start_seconds; void audioRef.current.play() } }}><span className="segment-time">{segment.start_seconds == null ? 'Time unavailable' : `${segment.start_seconds.toFixed(1)}s`}</span><span className="speaker-label">{segment.speaker_role === 'unknown' ? segment.speaker_label || 'Unknown speaker' : segment.speaker_role}</span><span className="segment-text">{segment.text}</span></button>) : <div className="empty-state">Transcript has not been created yet. Check the processing job.</div>}</article><article className="panel audit-panel"><div className="panel-heading"><div><h3>QA scorecard</h3><p>AI drafts require authorized review</p></div></div>{audits.length ? audits.map(audit => <div className="audit-card" key={audit.audit_id}><div className="audit-status"><strong>{audit.status === 'approved' ? audit.reviewed_score ?? audit.result?.overall_score ?? '—' : audit.status.toUpperCase()}</strong><span>Scorecard v{audit.result?.scorecard_version}</span></div>{audit.result?.criteria?.map((criterion: any) => <div className="criterion" key={criterion.criterion_id}><div><strong>{criterion.name}</strong><span>{criterion.status === 'assessed' ? `${criterion.score}/${criterion.maximum}` : criterion.status.replace('_',' ')}</span></div><p>{criterion.explanation}</p>{criterion.evidence?.map((evidence: any, i: number) => <blockquote key={i}>“{evidence.excerpt}”<small>{evidence.segment_ids?.join(', ')}</small></blockquote>)}{criterion.source_ids?.map((source: string) => <span className="source-chip" key={source}>Source {source.slice(0,8)}</span>)}</div>)}<AuditExtras audit={audit} />{user.role !== 'sales_manager' && <ScoreEditor audit={audit} onSave={(id, changes) => review(id, 'save_draft', changes)} disabled={busy} />}{audit.status === 'draft' && user.role !== 'sales_manager' && <div className="review-actions"><button className="primary-button" disabled={busy} onClick={() => review(audit.audit_id, 'approve')}>Approve draft</button><button className="secondary-button" disabled={busy} onClick={() => review(audit.audit_id, 'save_draft')}>Save as draft</button></div>}</div>) : <div className="empty-state"><strong>No audit yet</strong><p>Run an audit after importing a transcript and creating a scorecard.</p></div>}<FlagList flags={audits.flatMap((audit: any) => audit.flags ?? [])} canReview={user.role !== "sales_manager"} onDecision={reviewFlag} disabled={busy} /></article></section></>}

        {view === 'Knowledge Base' && <section className="panel form-panel"><div className="panel-heading"><div><h3>Knowledge Base</h3><p>Only approved documents are used for audit retrieval.</p></div><button className="date-filter" onClick={loadKnowledge}>Refresh</button></div>{user.role === 'admin' && <form onSubmit={uploadKnowledge} className="inline-form"><label>Document<input name="file" type="file" accept=".pdf,.docx,.txt" required /></label><label>Category<input name="category" placeholder="product, SOP, compliance" required /></label><label>Version<input name="version" placeholder="1.0" required /></label><button className="primary-button" disabled={busy}>Upload</button></form>}<div className="table-scroll"><table><thead><tr><th>Document</th><th>Category</th><th>Version</th><th>Status</th><th>Action</th></tr></thead><tbody>{documents.map(doc => <tr key={doc.document_id}><td>{doc.name}</td><td>{doc.category}</td><td>{doc.version}</td><td>{doc.status}</td><td>{user.role === 'admin' && doc.status !== 'rejected' && !doc.indexed_at ? <button className="text-button" onClick={() => approveDocument(doc.document_id)}>{doc.status === 'pending' ? 'Approve & index' : 'Retry indexing'}</button> : doc.indexed_at ? 'Indexed' : '—'}</td></tr>)}</tbody></table></div></section>}

        {view === 'Settings' && <section className="panel form-panel"><h2>Settings</h2><p>Role-based access is enforced by the API. Add users, teams, and scorecards through the documented admin API or local CLI.</p><div className="settings-card"><strong>Scorecards available</strong><span>{scorecards.length}</span><button className="date-filter" onClick={refresh}>Refresh</button></div>{!scorecards.length && <p className="muted">No scorecard is configured. An administrator must add a versioned scorecard before audits can run.</p>}</section>}

        {view === 'Reports' && <section className="panel form-panel"><h2>Approved audit reports</h2><p>Exports include only human-approved audits and honor the selected period and your permitted team scope.</p><div className="inline-form report-filter"><label>Start date<input type="date" value={reportStart} onChange={e => setReportStart(e.target.value)} /></label><label>End date<input type="date" value={reportEnd} onChange={e => setReportEnd(e.target.value)} /></label><button className="primary-button" disabled={busy} onClick={() => downloadReport('pdf')}>Download PDF</button><button className="secondary-button" disabled={busy} onClick={() => downloadReport('xlsx')}>Download XLSX</button></div></section>}

        {!['Overview','Analytics','Upload a call','Calls','Call Audits','Call review','Knowledge Base','Settings','Reports'].includes(view) && <section className="panel empty-state"><h2>{view}</h2><p>This workspace section is not available in the current MVP.</p></section>}
        <footer>SalesQA AI <span>·</span> Human-reviewed quality intelligence</footer>
      </div>
    </section>
  </main>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
