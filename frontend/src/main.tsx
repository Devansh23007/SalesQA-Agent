import React, { FormEvent, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import './app.css'
import './review.css'
import './review_accessibility.css'
import './review_extras.css'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1'
type User = { id: string; email: string; full_name: string; role: string }
type CallRow = { id: string; source_type: string; created_at: string; processing_status?: string | null; transcript_revision?: number }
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

function jobProgress(job: any) {
  const isAudit = job?.job_type === 'audit'
  if (job?.status === 'completed') return {
    title: isAudit ? 'Audit complete' : 'Transcription complete',
    detail: isAudit ? 'The draft audit is ready for review.' : 'The transcript is ready below.',
    tone: 'complete', symbol: '✓', active: false,
  }
  if (job?.status === 'failed') return {
    title: isAudit ? 'Audit failed' : 'Transcription failed',
    detail: job.error || 'The job stopped. Check the worker logs for details.',
    tone: 'failed', symbol: '!', active: false,
  }
  if (job?.status === 'retry_wait') return {
    title: 'Retry scheduled',
    detail: `A temporary issue occurred. The worker will retry${job.attempt_count ? ` (attempt ${job.attempt_count})` : ''}.`,
    tone: 'working', symbol: '↻', active: true,
  }
  if (job?.status === 'processing') return {
    title: isAudit ? 'Audit in progress' : 'Transcribing audio',
    detail: `${job.stage ? `Current step: ${job.stage.replaceAll('_', ' ')}. ` : ''}This can take a few minutes for a new model or a long call.`,
    tone: 'working', symbol: '◌', active: true,
  }
  return {
    title: isAudit ? 'Audit in queue' : 'Transcription in queue',
    detail: 'Your call is saved. Waiting for a worker to start processing it.',
    tone: 'queued', symbol: '◷', active: true,
  }
}

function JobProgressBanner({ job, busy, onRetry, onRefresh }: { job: any; busy: boolean; onRetry: () => void; onRefresh: () => void }) {
  const progress = jobProgress(job)
  return <section className={`job-progress job-progress-${progress.tone}`} role="status" aria-live="polite">
    <div className={`job-progress-symbol${progress.active ? ' is-active' : ''}`} aria-hidden="true">{progress.symbol}</div>
    <div className="job-progress-copy"><div className="job-progress-heading"><strong>{progress.title}</strong><span>{job.status.replaceAll('_', ' ')}</span></div>
      <p>{progress.detail}</p>{progress.active && <div className="job-progress-track" aria-label="Processing is underway"><span /></div>}
    </div>
    <div className="job-progress-actions">{job.attempt_count > 0 && <small>Attempt {job.attempt_count}</small>}
      {job.status === 'failed' && <button className="secondary-button" onClick={onRetry} disabled={busy}>Retry</button>}
      <button className="date-filter" onClick={onRefresh} disabled={busy}>Refresh status</button>
    </div>
  </section>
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
  const [reviewingAuditId, setReviewingAuditId] = useState<string | null>(null)
  const [calls, setCalls] = useState<CallRow[]>([])
  const [teams, setTeams] = useState<any[]>([])
  const [representatives, setRepresentatives] = useState<any[]>([])
  const [metrics, setMetrics] = useState<Metric | null>(null)
  const [selectedCall, setSelectedCall] = useState<CallRow | null>(null)
  const [transcript, setTranscript] = useState<any>(null)
  const [transcriptEditing, setTranscriptEditing] = useState(false)
  const [editedSegments, setEditedSegments] = useState<any[]>([])
  const [transcriptEditNote, setTranscriptEditNote] = useState('')
  const [transcriptHistory, setTranscriptHistory] = useState<any[]>([])
  const [audits, setAudits] = useState<any[]>([])
  const [scorecards, setScorecards] = useState<any[]>([])
  const [documents, setDocuments] = useState<any[]>([])
  const [reportStart, setReportStart] = useState('')
  const [reportEnd, setReportEnd] = useState('')
  const [filterStart, setFilterStart] = useState('')
  const [filterEnd, setFilterEnd] = useState('')
  const [filterTeam, setFilterTeam] = useState('')
  const [filterRep, setFilterRep] = useState('')
  const [callSourceFilter, setCallSourceFilter] = useState('')
  const [analyticsData, setAnalyticsData] = useState<any>(null)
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
      const callQuery = new URLSearchParams({ limit: '100' })
      if (callSourceFilter) callQuery.set('source_type', callSourceFilter)
      const [callRows, metricRows, cardRows] = await Promise.all([
        request(`/calls?${callQuery}`), request('/analytics/team'), request('/scorecards'),
      ])
      setCalls(callRows)
      setMetrics(metricRows)
      setScorecards(cardRows)
    } catch (e) { setError((e as Error).message) }
  }

  async function loadOrganization() {
    try {
      const [teamRows, repRows] = await Promise.all([request('/teams'), request('/representatives')])
      setTeams(teamRows); setRepresentatives(repRows)
    } catch (e) { setError((e as Error).message) }
  }

  async function refreshAnalytics() {
    setBusy(true); setError('')
    const query = new URLSearchParams()
    if (filterStart) query.set('start_date', filterStart)
    if (filterEnd) query.set('end_date', filterEnd)
    if (filterTeam && user?.role !== 'sales_manager') query.set('team_id', filterTeam)
    if (filterRep) query.set('representative_id', filterRep)
    const queryText = query.toString()
    const suffix = queryText ? `?${queryText}` : ''
    try {
      const [kpis, trends, repRows, criteria, compliance] = await Promise.all([
        request(`/analytics/team${suffix}`), request(`/analytics/trends${suffix}`),
        request(`/analytics/representatives${suffix}`), request(`/analytics/criteria${suffix}`),
        request(`/analytics/compliance${suffix}`),
      ])
      setMetrics(kpis)
      setAnalyticsData({ trends: trends.rows, representatives: repRows.rows, criteria: criteria.rows, compliance })
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function loadCalls() {
    setBusy(true); setError('')
    const query = new URLSearchParams({ limit: '100' })
    if (callSourceFilter) query.set('source_type', callSourceFilter)
    if (filterStart) query.set('start_date', filterStart)
    if (filterEnd) query.set('end_date', filterEnd)
    if (filterTeam && user?.role !== 'sales_manager') query.set('team_id', filterTeam)
    if (filterRep) query.set('representative_id', filterRep)
    try { setCalls(await request(`/calls?${query}`)) }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  useEffect(() => {
    if (!token) return
    request('/auth/me').then((data: User) => { setUser(data); refresh() }).catch(() => {
      localStorage.removeItem('salesqa_token'); setToken(''); setUser(null)
    })
  }, [token])

  useEffect(() => {
    if (!token) return
    if (view === 'Teams' || view === 'Representatives' || view === 'Upload a call') void loadOrganization()
    if (view === 'Analytics') void refreshAnalytics()
  }, [view, token])

  useEffect(() => {
    const jobId = processingStatus?.job_id
    if (!token || !jobId || !['queued', 'processing', 'retry_wait'].includes(processingStatus?.status)) return
    let active = true
    const poll = async () => {
      try {
        const job = await request(`/jobs/${jobId}`)
        if (active) {
          if (job.status === 'completed' && selectedCall?.id) {
            const detail = await request(`/calls/${selectedCall.id}`)
            if (!active) return
            setTranscript(detail.transcript)
            setProcessingStatus(detail.processing_status ?? job)
            void refresh()
          } else {
            setProcessingStatus(job)
          }
        }
      } catch { /* Keep the current status visible; the user can refresh the call. */ }
    }
    const timer = window.setInterval(poll, 1800)
    void poll()
    return () => { active = false; window.clearInterval(timer) }
  }, [token, processingStatus?.job_id, processingStatus?.status, selectedCall?.id])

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

  function auditKeyStorage(callId: string, scorecardId: string) {
    return `salesqa:audit-key:${user?.id ?? 'anonymous'}:${callId}:${scorecardId}`
  }

  async function startAudit(callId: string, scorecard: any) {
    const storageKey = auditKeyStorage(callId, scorecard.scorecard_id)
    const idempotencyKey = sessionStorage.getItem(storageKey) ?? crypto.randomUUID()
    sessionStorage.setItem(storageKey, idempotencyKey)
    const job = await request(`/calls/${callId}/audit?scorecard_id=${encodeURIComponent(scorecard.scorecard_id)}`, {
      method: 'POST', headers: { 'Idempotency-Key': idempotencyKey },
    })
    return { ...job, storageKey }
  }

  async function waitForJob(jobId: string) {
    const deadline = Date.now() + 5 * 60 * 1000
    let latest: any
    while (Date.now() < deadline) {
      latest = await request(`/jobs/${jobId}`)
      if (latest.status === 'completed') return latest
      if (latest.status === 'failed') {
        throw new Error(`${latest.error ?? 'Job failed.'}${latest.retryable ? ' Retry it from the call review.' : ''}`)
      }
      setNotice(`${latest.job_type === 'audit' ? 'Audit' : 'Transcription'} ${latest.stage ?? latest.status} · attempt ${latest.attempt_count ?? 0}`)
      await new Promise(resolve => window.setTimeout(resolve, 1400))
    }
    return latest
  }

  function logout() { localStorage.removeItem('salesqa_token'); setToken(''); setUser(null); setView('Overview') }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    const form = new FormData(event.currentTarget)
    try {
      const file = form.get('file') as File
      const representativeId = String(form.get('representative_id') ?? '')
      const route = tab === 'audio' ? '/calls/audio' : '/calls/transcripts'
      const data = await request(route, { method: 'POST', body: formDataWithFile(file, representativeId) })
      setNotice(tab === 'audio' ? `Call uploaded. Transcription job ${data.job_id} is ${data.status}.` : `Transcript imported as call ${data.call_id}.`)
      await refresh()
      if (tab === 'transcript' && scorecards.length) {
        const job = await startAudit(data.call_id, scorecards[0])
        const completed = await waitForJob(job.job_id)
        if (completed?.status === 'completed') sessionStorage.removeItem(job.storageKey)
        setNotice(completed?.status === 'completed' ? `Draft audit ${completed.audit_id} is ready for review.` : `Audit job ${job.job_id} is still running. Check its status from Calls.`)
      }
      setView('Calls')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  function formDataWithFile(file: File, representativeId = '') {
    const data = new FormData(); data.append('file', file)
    if (representativeId) data.append('representative_id', representativeId)
    return data
  }

  async function openCall(call: CallRow) {
    setSelectedCall(call); setError(''); setView('Call review')
    setTranscriptHistory([])
    try {
      const [detail, history] = await Promise.all([request(`/calls/${call.id}`), request(`/calls/${call.id}/audits`)] )
      const withFlags = await Promise.all(history.map(async (audit: any) => ({ ...audit, flags: await request(`/audits/${audit.audit_id}/flags`) })))
      setSelectedCall({ ...call, transcript_revision: detail.transcript_revision });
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

  async function removeDocument(id: string, name: string) {
    if (!window.confirm(`Remove "${name}" from the Knowledge Base?`)) return
    setBusy(true); setError('')
    try { await request(`/knowledge/documents/${id}`, { method: 'DELETE' }); setNotice(`Removed ${name}.`); await loadKnowledge() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function createAudit(call: CallRow) {
    if (!scorecards.length) { setError('Ask an administrator to create a scorecard first.'); return }
    setBusy(true); setError('')
    let requestedJobId = ''
    try {
      const job = await startAudit(call.id, scorecards[0])
      requestedJobId = job.job_id
      const completed = await waitForJob(job.job_id)
      if (completed?.status === 'completed') sessionStorage.removeItem(job.storageKey)
      await openCall(call)
      if (completed?.status === 'completed') setNotice(`Draft audit ${completed.audit_id} is ready for review.`)
      else setNotice(`Audit job ${job.job_id} is still running; its status will refresh on this call.`)
    }
    catch (e) {
      if (requestedJobId) {
        await openCall(call)
        setError((e as Error).message)
      } else setError((e as Error).message)
    } finally { setBusy(false) }
  }

  async function review(auditId: string, decision: string, changes: any[] = []) {
    setBusy(true); setReviewingAuditId(auditId); setError(''); setNotice('')
    try {
      const saved = await request(`/audits/${auditId}/review`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, note: 'Reviewed in SalesQA workspace', changes }) })
      if (selectedCall) await openCall(selectedCall)
      await refresh()
      setNotice(decision === 'approve' ? `Audit ${saved.status}. Approved audit totals have been refreshed.` : `Audit ${decision === 'reject' ? 'rejected' : 'saved as draft'}.`)
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false); setReviewingAuditId(null) }
  }

  async function reviewFlag(flagId: string, decision: string) {
    setBusy(true); setError('')
    try { await request(`/compliance/flags/${flagId}?decision=${decision}&note=${encodeURIComponent('Reviewed by QA analyst')}`, { method: 'PATCH' }); if (selectedCall) await openCall(selectedCall) }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function saveTranscriptCorrections() {
    if (!selectedCall || !transcript) return
    setBusy(true); setError(''); setNotice('')
    try {
      const updated = await request(`/calls/${selectedCall.id}/transcript?note=${encodeURIComponent(transcriptEditNote)}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...transcript, segments: editedSegments }),
      })
      setTranscript(updated.transcript); setTranscriptEditing(false); setTranscriptEditNote('')
      for (const card of scorecards) sessionStorage.removeItem(auditKeyStorage(selectedCall.id, card.scorecard_id))
      await openCall(selectedCall)
      setNotice(`Transcript saved as revision ${updated.transcript_revision}. Run a new audit before approving.`)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function loadTranscriptHistory() {
    if (!selectedCall) return
    setError('')
    try { setTranscriptHistory(await request(`/calls/${selectedCall.id}/transcript/revisions`)) }
    catch (e) { setError((e as Error).message) }
  }

  async function retryJob() {
    if (!processingStatus?.job_id) return
    setBusy(true); setError('')
    try {
      const job = await request(`/jobs/${processingStatus.job_id}/retry`, { method: 'POST' })
      setProcessingStatus({ ...processingStatus, status: 'queued', stage: 'queued' })
      await waitForJob(job.job_id)
      if (selectedCall) await openCall(selectedCall)
      setNotice(`${job.job_type === 'audit' ? 'Audit' : 'Transcription'} retry completed.`)
    }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function createTeam(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    const form = event.currentTarget
    const values = new FormData(form)
    try {
      await request('/teams', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: String(values.get('name') ?? '').trim() }) })
      form.reset(); await loadOrganization(); setNotice('Team created.')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function createRepresentative(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('')
    const form = event.currentTarget
    const values = new FormData(form)
    try {
      await request('/representatives', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: String(values.get('name') ?? '').trim(),
          email: String(values.get('email') ?? '').trim() || null,
          team_id: String(values.get('team_id') ?? '') || null }) })
      form.reset(); await loadOrganization(); setNotice('Representative created.')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function downloadReport(format: 'pdf' | 'xlsx') {
    setBusy(true); setError('')
    const query = new URLSearchParams()
    if (reportStart) query.set('start_date', reportStart)
    if (reportEnd) query.set('end_date', reportEnd)
    if (filterTeam && user?.role !== 'sales_manager') query.set('team_id', filterTeam)
    if (filterRep) query.set('representative_id', filterRep)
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
        {view === 'Overview' && <><section className="welcome"><div><span className="welcome-tag">SALES QUALITY INTELLIGENCE</span><h2>Good morning, {user.full_name.split(' ')[0]}</h2><p>Your call quality workspace is ready. Upload a call transcript to begin a review.</p><button className="primary-button" onClick={() => setView('Upload a call')}>＋ <span>Upload a call</span></button></div><div className="welcome-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="art-core">✳</div><div className="art-dot dot-a"/><div className="art-dot dot-b"/><div className="art-dot dot-c"/></div></section><section className="section-heading"><div><h3>Quality snapshot</h3><p>Based on approved audits</p></div><button className="date-filter" onClick={refresh}>◷ <span>Refresh metrics</span></button></section><section className="kpi-grid">{[['Calls received', metrics?.calls_received ?? 0, '↗', 'Since the start'],['Processed', metrics?.calls_processed ?? 0, '◷', 'Ready for review'],['Awaiting review', metrics?.audits_awaiting_review ?? 0, '◉', 'AI drafts'],['Avg. QA score', metrics?.average_approved_score == null ? '—' : `${metrics.average_approved_score}%`, '◎', `${metrics?.approved_audits ?? 0} approved audits`]].map(([name,value,icon,caption])=><article className="kpi-card" key={String(name)}><div className="kpi-top"><span>{name}</span><span className="kpi-icon">{icon}</span></div><strong>{value}</strong><small>{caption}</small></article>)}</section><section className="lower-grid"><article className="panel trend-panel"><div className="panel-heading"><div><h3>Quality score trend</h3><p>Approved audit totals for the selected range</p></div></div><div className="empty-chart"><div className="chart-grid"><span/><span/><span/><span/></div><div className="chart-empty-icon">⌁</div><strong>{metrics?.approved_audits ? `${metrics.approved_audits} approved audits` : 'No score data yet'}</strong><p>{metrics?.average_approved_score == null ? 'Approved audits will appear here.' : `Average approved score: ${metrics.average_approved_score}%`}</p></div></article><article className="panel activity-panel"><div className="panel-heading"><div><h3>Recent calls</h3><p>Latest uploaded conversations</p></div><button className="more-button" onClick={() => setView('Calls')}>View</button></div><div className="empty-activity"><span className="activity-icon">◷</span><strong>{calls.length ? `${calls.length} calls in your workspace` : 'Nothing to show yet'}</strong><button className="text-button" onClick={() => setView('Calls')}>Open call list</button></div></article></section></>}

        {view === 'Upload a call' && <section className="panel form-panel"><h2>Upload a call</h2><p>Transcript and audio uploads enter the same canonical call pipeline.</p><div className="tab-row"><button className={tab === 'transcript' ? 'selected' : ''} onClick={() => setTab('transcript')}>Upload transcript</button><button className={tab === 'audio' ? 'selected' : ''} onClick={() => setTab('audio')}>Upload audio</button></div><form onSubmit={upload} className="stack-form"><label>Choose a {tab === 'audio' ? 'WAV, MP3, or M4A' : 'TXT, CSV, or JSON'} file<input name="file" type="file" required accept={tab === 'audio' ? '.wav,.mp3,.m4a,audio/*' : '.txt,.csv,.json,text/plain,text/csv,application/json'} /></label><label>Representative<select name="representative_id"><option value="">Unassigned</option>{representatives.map(rep => <option key={rep.representative_id} value={rep.representative_id}>{rep.name}</option>)}</select></label>{tab === 'transcript' && <small>TXT uses “Speaker: text” per line. CSV requires speaker,text and optional start,end columns. Timestamps and roles are never invented.</small>}{tab === 'audio' && <small>Audio jobs run asynchronously. Speaker identities remain unknown until reviewed.</small>}<button className="primary-button" disabled={busy}>{busy ? 'Uploading…' : 'Start processing'}</button></form></section>}

        {(view === 'Calls' || view === 'Call Audits') && <section className="panel table-panel"><div className="panel-heading"><div><h3>Calls</h3><p>{calls.length} call records</p></div>{user.role !== 'sales_manager' && <button className="primary-button" onClick={() => setView('Upload a call')}>＋ Upload</button>}</div><div className="inline-form report-filter"><label>Source<select value={callSourceFilter} onChange={e => setCallSourceFilter(e.target.value)}><option value="">All types</option><option value="transcript">Transcript</option><option value="audio">Audio</option></select></label><label>Start date<input type="date" value={filterStart} onChange={e => setFilterStart(e.target.value)} /></label><label>End date<input type="date" value={filterEnd} onChange={e => setFilterEnd(e.target.value)} /></label>{user.role !== 'sales_manager' && <label>Team<select value={filterTeam} onChange={e => setFilterTeam(e.target.value)}><option value="">All permitted teams</option>{teams.map(team => <option key={team.team_id} value={team.team_id}>{team.name}</option>)}</select></label>}<label>Representative<select value={filterRep} onChange={e => setFilterRep(e.target.value)}><option value="">All permitted representatives</option>{representatives.filter(rep => !filterTeam || rep.team_id === filterTeam).map(rep => <option key={rep.representative_id} value={rep.representative_id}>{rep.name}</option>)}</select></label><button className="secondary-button" disabled={busy} onClick={loadCalls}>Apply filters</button></div>{calls.length ? <div className="table-scroll"><table><thead><tr><th>Call ID</th><th>Input</th><th>Processing</th><th>Uploaded</th><th>Action</th></tr></thead><tbody>{calls.map(call => <tr key={call.id}><td className="mono">{call.id.slice(0,8)}…</td><td>{call.source_type}</td><td>{call.processing_status ?? 'Ready'}</td><td>{new Date(call.created_at).toLocaleString()}</td><td><button className="text-button" onClick={() => openCall(call)}>Review</button>{user.role !== 'sales_manager' && <button className="text-button" disabled={busy} onClick={() => createAudit(call)}>Run audit</button>}</td></tr>)}</tbody></table></div> : <div className="empty-state"><strong>No calls yet</strong><p>Upload a transcript or audio recording to start a review.</p>{user.role !== 'sales_manager' && <button className="primary-button" onClick={() => setView('Upload a call')}>Upload a call</button>}</div>}</section>}

        {view === 'Call review' && selectedCall && <><section className="panel review-head"><div><span className="eyebrow">CALL / {selectedCall.source_type.toUpperCase()}</span><h2>Call {selectedCall.id.slice(0,8)}</h2>{processingStatus && <p className="processing-note">{processingStatus.job_type === 'audit' ? 'Audit' : 'Processing'}: {processingStatus.stage} · {processingStatus.status}{processingStatus.attempt_count ? ` · attempt ${processingStatus.attempt_count}` : ''}{processingStatus.error ? ` · ${processingStatus.error}` : ''}</p>}</div><button className="date-filter" onClick={() => setView('Calls')}>Back to calls</button></section>{processingStatus && <JobProgressBanner job={processingStatus} busy={busy} onRetry={retryJob} onRefresh={() => { if (selectedCall) void openCall(selectedCall) }} />}{selectedCall.source_type === 'audio' && <section className="panel audio-panel"><h3>Call recording</h3>{audioUrl ? <audio ref={audioRef} controls src={audioUrl}>Audio playback is not supported in this browser.</audio> : <p>Audio is still processing or unavailable.</p>}</section>}<section className="review-grid"><article className="panel transcript-panel"><div className="panel-heading"><div><h3>Transcript · revision {selectedCall.transcript_revision ?? 1}</h3><p>Speaker role and timestamps are shown only when available.</p></div>{transcript?.segments?.length && user.role !== 'sales_manager' && <div><button className="secondary-button" onClick={() => { setEditedSegments(JSON.parse(JSON.stringify(transcript.segments))); setTranscriptEditing(!transcriptEditing); setTranscriptEditNote('') }}>{transcriptEditing ? 'Cancel edits' : 'Correct transcript'}</button><button className="text-button" onClick={loadTranscriptHistory}>Revision history</button></div>}</div>{transcriptHistory.length > 0 && <div className="score-editor"><strong>Previous transcript revisions</strong>{transcriptHistory.map((revision: any) => <p key={revision.revision}>v{revision.revision} · {revision.note} · {revision.created_at ? new Date(revision.created_at).toLocaleString() : ''}</p>)}</div>}{transcriptEditing && <div className="score-editor"><label>Correction note<input value={transcriptEditNote} onChange={e => setTranscriptEditNote(e.target.value)} placeholder="Why is this transcript being corrected?" /></label>{editedSegments.map((segment, index) => <div className="score-editor" key={segment.segment_id}><strong>{segment.segment_id}</strong><label>Speaker role<select value={segment.speaker_role} onChange={e => setEditedSegments(rows => rows.map((row, i) => i === index ? { ...row, speaker_role: e.target.value } : row))}>{['sales_rep','customer','other','unknown'].map(role => <option key={role} value={role}>{role}</option>)}</select></label><label>Transcript text<input value={segment.text} onChange={e => setEditedSegments(rows => rows.map((row, i) => i === index ? { ...row, text: e.target.value } : row))} /></label></div>)}<button className="primary-button" disabled={busy || !transcriptEditNote.trim()} onClick={saveTranscriptCorrections}>Save corrections</button></div>}{transcript?.segments?.length ? transcript.segments.map((segment: any) => <button type="button" className="transcript-segment" key={segment.segment_id} onClick={() => { if (audioRef.current && segment.start_seconds != null) { audioRef.current.currentTime = segment.start_seconds; void audioRef.current.play() } }}><span className="segment-time">{segment.start_seconds == null ? 'Time unavailable' : `${segment.start_seconds.toFixed(1)}s`}</span><span className="speaker-label">{segment.speaker_role === 'unknown' ? segment.speaker_label || 'Unknown speaker' : segment.speaker_role}</span><span className="segment-text">{segment.text}</span></button>) : <div className="empty-state">Transcript has not been created yet. Check the processing job.</div>}</article><article className="panel audit-panel"><div className="panel-heading"><div><h3>QA scorecard</h3><p>AI drafts require authorized review</p></div></div>{audits.length ? audits.map((audit: any) => <div className="audit-card" key={audit.audit_id}><div className="audit-status"><strong>{audit.status === 'approved' ? audit.reviewed_score ?? audit.result?.overall_score ?? '—' : audit.status.toUpperCase()}</strong><span>Scorecard v{audit.result?.scorecard_version} · transcript v{audit.transcript_revision}</span></div>{audit.outdated && <p className="error-banner">Transcript changed after this audit. Run a new audit before approval.</p>}{audit.result?.criteria?.map((criterion: any) => <div className="criterion" key={criterion.criterion_id}><div><strong>{criterion.name}</strong><span>{criterion.status === 'assessed' ? `${criterion.score}/${criterion.maximum}` : criterion.status.replace('_',' ')}</span></div><p>{criterion.explanation}</p>{criterion.evidence?.map((evidence: any, i: number) => <blockquote key={i}>“{evidence.excerpt}”<small>{evidence.segment_ids?.join(', ')}</small></blockquote>)}{criterion.source_ids?.map((source: string) => <span className="source-chip" key={source}>Source {source.slice(0,8)}</span>)}</div>)}<AuditExtras audit={audit} />{user.role !== 'sales_manager' && !audit.outdated && <ScoreEditor audit={audit} onSave={(id, changes) => review(id, 'save_draft', changes)} disabled={busy} />}{audit.status === 'draft' && !audit.outdated && user.role !== 'sales_manager' && <div className="review-actions"><button className="primary-button" disabled={busy} onClick={() => review(audit.audit_id, 'approve')}>{reviewingAuditId === audit.audit_id ? 'Approving…' : 'Approve draft'}</button><button className="secondary-button" disabled={busy} onClick={() => review(audit.audit_id, 'save_draft')}>Save as draft</button></div>}</div>) : <div className="empty-state"><strong>No audit yet</strong><p>Run an audit after importing a transcript and creating a scorecard.</p></div>}<FlagList flags={audits.flatMap((audit: any) => audit.flags ?? [])} canReview={user.role !== "sales_manager"} onDecision={reviewFlag} disabled={busy} /></article></section></>}

        {view === 'Analytics' && <>
          <section className="panel form-panel"><div className="panel-heading"><div><h3>Performance analytics</h3><p>Only human-approved audits contribute to quality scores.</p></div><div className="analytics-actions"><button className="secondary-button" disabled={busy} onClick={() => downloadReport('pdf')}>Export PDF</button><button className="secondary-button" disabled={busy} onClick={() => downloadReport('xlsx')}>Export XLSX</button></div></div><div className="inline-form report-filter"><label>Start date<input type="date" value={filterStart} onChange={e => setFilterStart(e.target.value)} /></label><label>End date<input type="date" value={filterEnd} onChange={e => setFilterEnd(e.target.value)} /></label>{user.role !== 'sales_manager' && <label>Team<select value={filterTeam} onChange={e => setFilterTeam(e.target.value)}><option value="">All permitted teams</option>{teams.map(team => <option key={team.team_id} value={team.team_id}>{team.name}</option>)}</select></label>}<label>Representative<select value={filterRep} onChange={e => setFilterRep(e.target.value)}><option value="">All permitted representatives</option>{representatives.filter(rep => !filterTeam || rep.team_id === filterTeam).map(rep => <option key={rep.representative_id} value={rep.representative_id}>{rep.name}</option>)}</select></label><button className="primary-button" onClick={refreshAnalytics} disabled={busy}>Apply filters</button>{(filterStart || filterEnd || filterTeam || filterRep) && <button className="text-button" onClick={() => { setFilterStart(''); setFilterEnd(''); setFilterTeam(''); setFilterRep('') }}>Clear</button>}</div></section>
          <section className="analytics-grid">{[
            ['Calls received', metrics?.calls_received ?? 0, metrics?.calls_received ? `${Math.round(((metrics?.calls_processed ?? 0) / metrics.calls_received) * 100)}% processed` : 'No calls yet'],
            ['Calls processed', metrics?.calls_processed ?? 0, 'Canonical transcript ready'],
            ['Awaiting review', metrics?.audits_awaiting_review ?? 0, 'AI drafts pending sign-off'],
            ['Approved QA avg', metrics?.average_approved_score == null ? '—' : `${metrics.average_approved_score}%`, `${metrics?.approved_audits ?? 0} approved audits`],
            ['Compliance flags', analyticsData?.compliance?.total_flags ?? 0, `${analyticsData?.compliance?.by_status?.confirmed ?? 0} confirmed · ${analyticsData?.compliance?.by_status?.potential ?? 0} potential`],
          ].map(([label, value, caption]) => <article className="kpi-card" key={String(label)}><span>{label}</span><strong>{value}</strong><small>{caption}</small></article>)}</section>
          <section className="lower-grid"><article className="panel table-panel"><div className="panel-heading"><div><h3>Weekly approved score trend</h3><p>Mean reviewed score across approved audits</p></div></div>{analyticsData?.trends?.length ? <div className="trend-bars" role="img" aria-label="Weekly approved score trend">{analyticsData.trends.map((row: any) => <div className="trend-col" key={row.period_start}><span className="trend-val">{row.average_approved_score}%</span><div className="trend-bar-wrap"><div className="trend-bar" style={{ height: `${Math.max(4, Math.min(100, row.average_approved_score))}%` }} title={`${row.period_start}: ${row.average_approved_score}% (${row.approved_audits} audits)`} /></div><span className="trend-lbl">{row.period_start}<br />({row.approved_audits})</span></div>)}</div> : <p className="empty-state">No approved audits in this period.</p>}</article><article className="panel table-panel"><div className="panel-heading"><div><h3>Compliance flag breakdown</h3><p>Status and severity distribution</p></div></div>{analyticsData?.compliance ? <div className="bar-list"><p><strong>{analyticsData.compliance.total_flags}</strong> total flags in the selected period</p><div><small className="muted">By review status</small><div className="pill-group">{Object.entries(analyticsData.compliance.by_status).length ? Object.entries(analyticsData.compliance.by_status).map(([key, value]) => <span className="stat-pill" key={`s-${key}`}><span>{key}</span><strong>{String(value)}</strong></span>) : <span className="muted">None</span>}</div></div><div><small className="muted">By severity</small><div className="pill-group">{Object.entries(analyticsData.compliance.by_severity).length ? Object.entries(analyticsData.compliance.by_severity).map(([key, value]) => <span className="stat-pill" key={`sev-${key}`}><span>{key}</span><strong>{String(value)}</strong></span>) : <span className="muted">None</span>}</div></div></div> : <p className="empty-state">Choose filters and apply to load compliance data.</p>}</article></section>
          <section className="panel table-panel"><div className="panel-heading"><div><h3>Criterion performance</h3><p>Average percentage of maximum points across approved audits</p></div></div>{analyticsData?.criteria?.length ? <div className="bar-list">{analyticsData.criteria.map((row: any) => { const tone = row.average_percent >= 80 ? 'is-good' : row.average_percent >= 60 ? 'is-mid' : 'is-low'; return <div className="bar-row" key={`${row.scorecard_id}-${row.scorecard_version}-${row.criterion_id}`}><div className="bar-meta"><strong>{row.name} <small>· scorecard v{row.scorecard_version} · {row.assessed_count} samples</small></strong><span>{row.average_percent}%</span></div><div className="bar-track"><div className={`bar-fill ${tone}`} style={{ width: `${Math.max(0, Math.min(100, row.average_percent))}%` }} /></div></div> })}</div> : <p className="empty-state">No assessed criteria in approved audits.</p>}</section>
          <section className="panel table-panel"><div className="panel-heading"><div><h3>Representative performance</h3><p>Quality averages paired with call volume</p></div></div>{analyticsData?.representatives?.length ? <div className="table-scroll"><table><thead><tr><th>Representative</th><th>Calls</th><th>Processed</th><th>Approved audits</th><th>Approved score</th></tr></thead><tbody>{analyticsData.representatives.map((row: any) => <tr key={row.representative_id}><td>{row.name}</td><td>{row.calls_received}</td><td>{row.calls_processed}</td><td>{row.approved_audits}</td><td>{row.average_approved_score == null ? '—' : <div className="bar-meta"><span>{row.average_approved_score}%</span><div className="bar-track" style={{ width: '90px' }}><div className={`bar-fill ${row.average_approved_score >= 80 ? 'is-good' : row.average_approved_score >= 60 ? 'is-mid' : 'is-low'}`} style={{ width: `${Math.max(0, Math.min(100, row.average_approved_score))}%` }} /></div></div>}</td></tr>)}</tbody></table></div> : <p className="empty-state">No representative data in this period.</p>}</section>
        </>}

        {view === 'Teams' && <section className="panel form-panel"><div className="panel-heading"><div><h3>Teams</h3><p>Teams available to your role.</p></div><button className="date-filter" onClick={loadOrganization}>Refresh</button></div>{user.role === 'admin' && <form onSubmit={createTeam} className="inline-form"><label>Team name<input name="name" required maxLength={160} /></label><button className="primary-button" disabled={busy}>Create team</button></form>}<div className="table-scroll"><table><thead><tr><th>Team</th><th>Team ID</th></tr></thead><tbody>{teams.map(team => <tr key={team.team_id}><td>{team.name}</td><td className="mono">{team.team_id}</td></tr>)}</tbody></table></div></section>}

        {view === 'Representatives' && <section className="panel form-panel"><div className="panel-heading"><div><h3>Representatives</h3><p>Representative assignment powers filtered team analytics.</p></div><button className="date-filter" onClick={loadOrganization}>Refresh</button></div>{user.role === 'admin' && <form onSubmit={createRepresentative} className="inline-form"><label>Name<input name="name" required maxLength={160} /></label><label>Email<input name="email" type="email" /></label><label>Team<select name="team_id"><option value="">Unassigned</option>{teams.map(team => <option key={team.team_id} value={team.team_id}>{team.name}</option>)}</select></label><button className="primary-button" disabled={busy}>Create representative</button></form>}<div className="table-scroll"><table><thead><tr><th>Name</th><th>Email</th><th>Team</th></tr></thead><tbody>{representatives.map(rep => <tr key={rep.representative_id}><td>{rep.name}</td><td>{rep.email ?? '—'}</td><td>{teams.find(team => team.team_id === rep.team_id)?.name ?? 'Unassigned'}</td></tr>)}</tbody></table></div></section>}

        {view === 'Knowledge Base' && <section className="panel form-panel"><div className="panel-heading"><div><h3>Knowledge Base</h3><p>Only approved documents are used for audit retrieval.</p></div><button className="date-filter" onClick={loadKnowledge}>Refresh</button></div>{user.role === 'admin' && <form onSubmit={uploadKnowledge} className="inline-form"><label>Document<input name="file" type="file" accept=".pdf,.docx,.txt" required /></label><label>Category<input name="category" placeholder="product, SOP, compliance" required /></label><label>Version<input name="version" placeholder="1.0" required /></label><button className="primary-button" disabled={busy}>Upload</button></form>}<div className="table-scroll"><table><thead><tr><th>Document</th><th>Category</th><th>Version</th><th>Status</th><th>Action</th></tr></thead><tbody>{documents.map(doc => <tr key={doc.document_id}><td>{doc.name}</td><td>{doc.category}</td><td>{doc.version}</td><td>{doc.status}</td><td><div className="review-actions">{user.role === 'admin' && doc.status !== 'rejected' && !doc.indexed_at ? <button className="text-button" disabled={busy} onClick={() => approveDocument(doc.document_id)}>{doc.status === 'pending' ? 'Approve & index' : 'Retry indexing'}</button> : doc.indexed_at ? <span>Indexed</span> : <span>—</span>}{user.role === 'admin' && <button className="text-button" disabled={busy} onClick={() => removeDocument(doc.document_id, doc.name)}>Remove</button>}</div></td></tr>)}</tbody></table></div></section>}

        {view === 'Settings' && <section className="panel form-panel"><h2>Settings</h2><p>Role-based access is enforced by the API. Add users, teams, and scorecards through the documented admin API or local CLI.</p><div className="settings-card"><strong>Scorecards available</strong><span>{scorecards.length}</span><button className="date-filter" onClick={refresh}>Refresh</button></div>{!scorecards.length && <p className="muted">No scorecard is configured. An administrator must add a versioned scorecard before audits can run.</p>}</section>}

        {view === 'Reports' && <section className="panel form-panel"><h2>Approved audit reports</h2><p>Exports include only human-approved audits and honor the selected period and your permitted team scope.</p><div className="inline-form report-filter"><label>Start date<input type="date" value={reportStart} onChange={e => setReportStart(e.target.value)} /></label><label>End date<input type="date" value={reportEnd} onChange={e => setReportEnd(e.target.value)} /></label>{user.role !== 'sales_manager' && <label>Team<select value={filterTeam} onChange={e => setFilterTeam(e.target.value)}><option value="">All permitted teams</option>{teams.map(team => <option key={team.team_id} value={team.team_id}>{team.name}</option>)}</select></label>}<label>Representative<select value={filterRep} onChange={e => setFilterRep(e.target.value)}><option value="">All permitted representatives</option>{representatives.filter(rep => !filterTeam || rep.team_id === filterTeam).map(rep => <option key={rep.representative_id} value={rep.representative_id}>{rep.name}</option>)}</select></label><button className="primary-button" disabled={busy} onClick={() => downloadReport('pdf')}>Download PDF</button><button className="secondary-button" disabled={busy} onClick={() => downloadReport('xlsx')}>Download XLSX</button></div></section>}

        {!['Overview','Analytics','Upload a call','Calls','Call Audits','Call review','Knowledge Base','Settings','Reports'].includes(view) && <section className="panel empty-state"><h2>{view}</h2><p>This workspace section is not available in the current MVP.</p></section>}
        <footer>SalesQA AI <span>·</span> Human-reviewed quality intelligence</footer>
      </div>
    </section>
  </main>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
