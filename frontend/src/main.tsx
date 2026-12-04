import React, { FormEvent, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { AnalyticsView } from './AnalyticsView'
import { CallAuditsView } from './CallAuditsView'
import { KnowledgeBaseView } from './KnowledgeBaseView'
import { SettingsView } from './SettingsView'
import { Icon, NAV_ICONS, StatusPill } from './ui'
import './styles.css'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1'
type User = { id: string; email: string; full_name: string }
type CallRow = { id: string; source_type: string; label?: string | null; created_at: string; processing_status?: string | null; transcript_revision?: number }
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
    detail: job.queue_position ? `Your call is saved. It is number ${job.queue_position} in the worker queue.` : 'Your call is saved. Waiting for a worker to start processing it.',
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
  return <section className="audit-extras">{audit.sources?.length > 0 && <div><h4>Approved knowledge sources</h4>{audit.sources.map((source: any, index: number) => <p className="source-line" key={`${source.document_id}-${index}`}>{source.document_name} · v{source.version}{source.page ? ` · page ${source.page}` : ''}</p>)}</div>}{(feedback.strengths?.length > 0 || feedback.improvements?.length > 0) && <div><h4>Coaching feedback</h4>{feedback.strengths?.map((item: any, index: number) => <p className="feedback-line" key={`s-${index}`}><strong>Strength · {item.criterion}:</strong> {item.observed_behavior}</p>)}{feedback.improvements?.map((item: any, index: number) => <p className="feedback-line" key={`i-${index}`}><strong>Opportunity · {item.criterion}:</strong> {item.next_action}{item.coaching_evidence && <small> Grounded in “{item.coaching_evidence}”</small>}</p>)}</div>}</section>
}

function greeting() {
  const hour = new Date().getHours()
  return hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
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
  const [metrics, setMetrics] = useState<Metric | null>(null)
  const [selectedCall, setSelectedCall] = useState<CallRow | null>(null)
  const [transcript, setTranscript] = useState<any>(null)
  const [transcriptEditing, setTranscriptEditing] = useState(false)
  const [editedSegments, setEditedSegments] = useState<any[]>([])
  const [transcriptEditNote, setTranscriptEditNote] = useState('')
  const [transcriptHistory, setTranscriptHistory] = useState<any[]>([])
  const [audits, setAudits] = useState<any[]>([])
  const [auditQueue, setAuditQueue] = useState<any[]>([])
  const [auditStatusFilter, setAuditStatusFilter] = useState('')
  const [complianceRules, setComplianceRules] = useState<any[]>([])
  const [scorecards, setScorecards] = useState<any[]>([])
  const [documents, setDocuments] = useState<any[]>([])
  const [reportStart, setReportStart] = useState('')
  const [reportEnd, setReportEnd] = useState('')
  const [filterStart, setFilterStart] = useState('')
  const [filterEnd, setFilterEnd] = useState('')
  const [filterLabel, setFilterLabel] = useState('')
  const [filterScorecard, setFilterScorecard] = useState('')
  const [callSourceFilter, setCallSourceFilter] = useState('')
  const [analyticsData, setAnalyticsData] = useState<any>(null)
  const [tab, setTab] = useState<'transcript' | 'audio'>('transcript')
  const [audioUrl, setAudioUrl] = useState('')
  const [processingStatus, setProcessingStatus] = useState<any>(null)
  const [health, setHealth] = useState<any>(null)
  const [showSignup, setShowSignup] = useState(false)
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

  async function refreshAnalytics() {
    setBusy(true); setError('')
    const query = new URLSearchParams()
    if (filterStart) query.set('start_date', filterStart)
    if (filterEnd) query.set('end_date', filterEnd)
    if (filterLabel) query.set('label', filterLabel)
    if (filterScorecard) query.set('scorecard_id', filterScorecard)
    const queryText = query.toString()
    const suffix = queryText ? `?${queryText}` : ''
    try {
      const requests = await Promise.allSettled([
        request(`/analytics/team${suffix}`), request(`/analytics/trends${suffix}`),
        request(`/analytics/labels${suffix}`), request(`/analytics/criteria${suffix}`),
        request(`/analytics/compliance${suffix}`), request('/scorecards'),
      ])
      const values = requests.map(result => result.status === 'fulfilled' ? result.value : null)
      setMetrics(values[0])
      setAnalyticsData({ trends: values[1]?.rows ?? [], labels: values[2]?.rows ?? [],
        criteria: values[3]?.rows ?? [], compliance: values[4] })
      if (values[5]) setScorecards(values[5])
      const names = ['workspace totals', 'trends', 'label groups', 'criteria', 'compliance', 'scorecards']
      const failed = requests.flatMap((result, index) => result.status === 'rejected' ? [names[index]] : [])
      if (failed.length) setError(`Some analytics data could not be loaded: ${failed.join(', ')}. Retry after checking the API.`)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function loadCalls() {
    setBusy(true); setError('')
    const query = new URLSearchParams({ limit: '100' })
    if (callSourceFilter) query.set('source_type', callSourceFilter)
    if (filterStart) query.set('start_date', filterStart)
    if (filterEnd) query.set('end_date', filterEnd)
    if (filterLabel) query.set('label', filterLabel)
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
    if (view === 'Analytics') void refreshAnalytics()
    if (view === 'Call Audits') void loadAuditQueue(auditStatusFilter)
    if (view === 'Settings') void loadSettings()
    if (view === 'Overview') { void loadKnowledge(); void loadHealth() }
  }, [view, token])

  async function loadAuditQueue(status = auditStatusFilter) {
    setBusy(true); setError('')
    try {
      const qs = status ? `?status=${encodeURIComponent(status)}` : ''
      setAuditQueue(await request(`/audits${qs}`))
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function loadSettings() {
    try {
      const [cards, rules] = await Promise.all([request('/scorecards'), request('/compliance-rules')])
      setScorecards(cards); setComplianceRules(rules)
    } catch (e) { setError((e as Error).message) }
  }

  async function createRule(payload: { name: string; category: string; required_phrase: string; rule_type: string; severity: string }) {
    setBusy(true); setError('')
    try { await request('/compliance-rules', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }); setNotice('Compliance rule added.'); await loadSettings() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function toggleRule(ruleId: string, isActive: boolean) {
    setBusy(true); setError('')
    try { await request(`/compliance-rules/${ruleId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ is_active: isActive }) }); await loadSettings() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function createScorecardFromJson(jsonText: string) {
    setBusy(true); setError('')
    try {
      const parsed = JSON.parse(jsonText)
      await request('/scorecards', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(parsed) })
      setNotice('Scorecard created.'); await loadSettings()
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function deleteCall(callId: string) {
    if (!window.confirm('Hide this call from your workspace? Its review history will be retained.')) return
    setBusy(true); setError('')
    try { await request(`/calls/${callId}`, { method: 'DELETE' }); setNotice('Call deleted.'); await loadCalls() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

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
      if (!response.ok) {
        let message = 'Email or password was not accepted'
        try { const body = await response.json(); message = body.error?.message ?? body.detail ?? message } catch { /* no response JSON */ }
        throw new Error(message)
      }
      const data = await response.json(); localStorage.setItem('salesqa_token', data.access_token); setToken(data.access_token)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const form = new FormData(event.currentTarget)
    try {
      const response = await fetch(`${API}/auth/register`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: form.get('email'), name: form.get('name'), password: form.get('password') }) })
      if (!response.ok) {
        let message = `Registration failed (${response.status})`
        try { const body = await response.json(); message = body.error?.message ?? body.detail ?? message } catch { /* no response JSON */ }
        throw new Error(message)
      }
      const data = await response.json(); localStorage.setItem('salesqa_token', data.access_token); setToken(data.access_token); setShowSignup(false)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function updateProfile(name: string) {
    setBusy(true); setError('')
    try { const updated = await request('/auth/me', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) }); setUser(updated); setNotice('Account name updated.') }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function changePassword(currentPassword: string, newPassword: string) {
    setBusy(true); setError('')
    try { await request('/auth/me/password', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) }); setNotice('Password changed.') }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function deleteAccount(password: string) {
    setBusy(true); setError('')
    try { await request('/auth/me', { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }) }); logout() }
    catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  async function loadHealth() {
    try { setHealth(await request('/health/components')) }
    catch { setHealth(null) }
  }

  async function loadSampleData() {
    setBusy(true); setError(''); setNotice('Preparing sample call, policies and audit…')
    try {
      const sample = await request('/auth/sample-data', { method: 'POST' })
      const call: CallRow = { id: sample.call_id, source_type: 'transcript', label: 'Sample call', created_at: new Date().toISOString() }
      await refresh(); await loadKnowledge(); await openCall(call)
      setNotice(`Long fictional demo loaded. Audit job is ${sample.status}; the call page will show its progress.`)
    } catch (e) { setError((e as Error).message); setNotice('') }
    finally { setBusy(false) }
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

  async function waitForJob(jobId: string, timeoutMs = 5 * 60 * 1000) {
    const deadline = Date.now() + timeoutMs
    let latest: any
    while (Date.now() < deadline) {
      latest = await request(`/jobs/${jobId}`)
      setProcessingStatus(latest)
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
      const label = String(form.get('label') ?? '').trim()
      const route = tab === 'audio' ? '/calls/audio' : '/calls/transcripts'
      const data = await request(route, { method: 'POST', body: formDataWithFile(file, label) })
      setNotice(tab === 'audio' ? `Call uploaded. Transcription job ${data.job_id} is ${data.status}.` : `Transcript imported as call ${data.call_id}.`)
      await refresh()
      if (tab === 'transcript' && scorecards.length) {
        const job = await startAudit(data.call_id, scorecards[0])
        const completed = await waitForJob(job.job_id)
        if (completed?.status === 'completed') sessionStorage.removeItem(job.storageKey)
        setNotice(completed?.status === 'completed' ? `Draft audit ${completed.audit_id} is ready for review.` : `Audit job ${job.job_id} is still running. Check its status from Calls.`)
      }
      if (tab === 'audio') {
        const callRow: CallRow = { id: data.call_id, source_type: 'audio', label, created_at: new Date().toISOString(), processing_status: data.status }
        setView('Call review')
        await openCall(callRow)
        void continueAudioPipeline(callRow, data.job_id)
      } else setView('Calls')
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  function formDataWithFile(file: File, label = '') {
    const data = new FormData(); data.append('file', file)
    if (label) data.append('label', label)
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

  async function continueAudioPipeline(call: CallRow, transcriptionJobId: string) {
    try {
      const transcription = await waitForJob(transcriptionJobId, 70 * 60 * 1000)
      if (transcription?.status !== 'completed') {
        setNotice('Transcription is still running. The call page will show its current state; refresh it to check again.')
        return
      }
      await openCall(call)
      await refresh()
      const detail = await request(`/calls/${call.id}`)
      const unknownSpeakers = (detail.transcript?.segments ?? []).filter((segment: any) => segment.speaker_role === 'unknown').length
      if (unknownSpeakers) {
        setNotice(`Transcription complete. Assign speaker roles to ${unknownSpeakers} segment${unknownSpeakers === 1 ? '' : 's'} before running an audit.`)
        return
      }
      if (!scorecards.length) {
        setNotice('Transcription complete. Add a scorecard before running an audit.')
        return
      }
      const job = await startAudit(call.id, scorecards[0])
      const completed = await waitForJob(job.job_id, 15 * 60 * 1000)
      if (completed?.status === 'completed') {
        sessionStorage.removeItem(job.storageKey)
        await openCall(call)
        setNotice(`Transcription and audit complete. Draft ${completed.audit_id} is ready for review.`)
      }
    } catch (e) {
      setError((e as Error).message)
      await openCall(call)
    }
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
    const note = decision === 'reject' || changes.length
      ? window.prompt(decision === 'reject' ? 'Why are you rejecting this audit?' : 'Why are you changing the score?')?.trim()
      : `Approved by ${user?.full_name ?? 'reviewer'}`
    if ((decision === 'reject' || changes.length) && !note) return
    if ((decision === 'reject' || changes.length) && (note?.length ?? 0) < 8) {
      setError('Please enter a short reason of at least 8 characters.')
      return
    }
    const targetAudit = audits.find(audit => audit.audit_id === auditId)
    const lowCoverage = decision === 'approve' && (targetAudit?.result?.coverage_percent ?? 100) < 50
    const acknowledgeLowCoverage = lowCoverage && window.confirm(
      `This audit has only ${targetAudit?.result?.coverage_percent ?? 0}% scorecard coverage. Approve it anyway? This acknowledgement will be recorded.`)
    if (lowCoverage && !acknowledgeLowCoverage) return
    setBusy(true); setReviewingAuditId(auditId); setError(''); setNotice('')
    try {
      const saved = await request(`/audits/${auditId}/review`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, note, changes, acknowledge_low_coverage: Boolean(acknowledgeLowCoverage) }) })
      if (selectedCall) await openCall(selectedCall)
      await refresh()
      setNotice(decision === 'approve' ? `Audit ${saved.status}. Approved audit totals have been refreshed.` : `Audit ${decision === 'reject' ? 'rejected' : 'saved as draft'}.`)
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false); setReviewingAuditId(null) }
  }

  async function reviewFlag(flagId: string, decision: string) {
    const note = window.prompt(`Why are you marking this flag ${decision}?`)?.trim()
    if (!note) return
    setBusy(true); setError('')
    try { await request(`/compliance/flags/${flagId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, note }) }); if (selectedCall) await openCall(selectedCall) }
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

  async function downloadReport(format: 'pdf' | 'xlsx') {
    setBusy(true); setError('')
    const query = new URLSearchParams()
    if (reportStart) query.set('start_date', reportStart)
    if (reportEnd) query.set('end_date', reportEnd)
    if (filterLabel) query.set('label', filterLabel)
    if (filterScorecard) query.set('scorecard_id', filterScorecard)
    try {
      const response = await fetch(`${API}/analytics/reports/audits.${format}?${query}`, { headers: { Authorization: `Bearer ${token}` } })
      if (!response.ok) throw new Error('Report export failed')
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement('a'); link.href = url; link.download = `salesqa-approved-audits.${format}`; link.click(); URL.revokeObjectURL(url)
    } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  if (!token || !user) return <main className="login-page"><form className="login-card" onSubmit={showSignup ? register : login}><div className="brand login-brand"><span className="brand-mark">SQ</span><span>SalesQA<span className="brand-light"> AI</span></span></div><span className="login-tag">Quality workspace</span><h1>{showSignup ? 'Create your account' : 'Welcome back'}</h1><p>{showSignup ? 'Start a private workspace for your calls and audits.' : 'Sign in to review calls and coaching.'}</p>{showSignup && <label>Name<input required name="name" autoComplete="name" maxLength={160} /></label>}<label>Email<input required name="email" type="email" autoComplete="username" /></label><label>Password<input required name="password" type="password" autoComplete={showSignup ? 'new-password' : 'current-password'} minLength={showSignup ? 12 : undefined} /></label>{error && <div className="alert error">{error}</div>}<button className="primary-button login-submit" disabled={busy}>{busy ? 'Please wait…' : showSignup ? 'Create account' : 'Sign in'}</button><button type="button" className="text-button" onClick={() => { setShowSignup(!showSignup); setError('') }}>{showSignup ? 'Already have an account? Sign in' : 'Create a new account'}</button><small>{showSignup ? 'Passwords must have at least 12 characters.' : 'Your account data is visible only to you.'}</small></form></main>

  const nav = ['Overview', 'Calls', 'Call Audits', 'Knowledge Base', 'Analytics', 'Reports', 'Settings']
  return <main className="shell">
    <aside className="sidebar"><div className="brand"><span className="brand-mark">SQ</span><span>SalesQA<span className="brand-light"> AI</span></span></div><p className="nav-label">Workspace</p><nav>{nav.map(item => <a href="#" aria-current={view === item ? 'page' : undefined} onClick={e => { e.preventDefault(); setView(item); setError(''); if (item === 'Knowledge Base') loadKnowledge(); if (item === 'Overview') { refresh(); void loadHealth() } if (item === 'Analytics') refresh() }} className={view === item ? 'active' : ''} key={item}><Icon name={NAV_ICONS[item]} />{item}</a>)}</nav><div className="sidebar-bottom"><div className="avatar">{user.full_name.slice(0,2).toUpperCase()}</div><div><strong>{user.full_name}</strong><small>Personal account</small></div><button className="icon-button" aria-label="Sign out" title="Sign out" onClick={logout}><Icon name="logout" /></button></div></aside>
    <section className="main-area"><header className="topbar"><div><span className="crumb">Workspace / {view}</span><h1>{view}</h1></div><div className="top-actions"><button className="primary-button" onClick={() => { setView('Upload a call'); setNotice(''); setError('') }}><Icon name="plus" size={16} /><span>Upload a call</span></button><div className="user-chip"><div className="user-avatar">{user.full_name[0]}</div><span>{user.full_name}</span></div></div></header>
      <div className="content">{error && <div className="alert error" role="alert">{error}</div>}{notice && <div className="alert success" role="status">{notice}<button onClick={() => setNotice('')} aria-label="Dismiss">×</button></div>}
        {view === 'Overview' && <>
          <section className="welcome"><div><span className="login-tag">Sales quality intelligence</span><h2>{greeting()}, {user.full_name.split(' ')[0]}</h2><p>Follow the four-step QA workflow below: upload approved policy docs, import a call, run the AI draft audit, review evidence, and export approved analytics.</p><div className="analytics-actions"><button className="primary-button" onClick={() => setView('Upload a call')}><Icon name="plus" size={16} /><span>Upload a call</span></button><button className="secondary-button" onClick={() => setView('Call Audits')}>Open audit queue</button></div></div><div className="welcome-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="art-core">✳</div><div className="art-dot dot-a"/><div className="art-dot dot-b"/><div className="art-dot dot-c"/></div></section>
          <section className="panel"><div className="panel-heading"><div><h3>Getting started</h3><p>Complete each step in order for grounded, human-reviewed QA audits.</p></div></div><div className="onboarding-steps">
            <div className={`step-card${documents.some(d => d.indexed_at) ? ' is-done' : ''}`}><strong className="step-title"><span className="step-num">{documents.some(d => d.indexed_at) ? <Icon name="check" size={14} /> : 1}</span>Knowledge & rules</strong><p>{documents.filter(d => d.indexed_at).length} indexed {documents.filter(d => d.indexed_at).length === 1 ? 'document' : 'documents'} · {scorecards.length} {scorecards.length === 1 ? 'scorecard' : 'scorecards'}.</p><button className="text-button" onClick={() => setView('Knowledge Base')}>Open Knowledge Base</button></div>
            <div className={`step-card${calls.length ? ' is-done' : ''}`}><strong className="step-title"><span className="step-num">{calls.length ? <Icon name="check" size={14} /> : 2}</span>Upload a call</strong><p>{calls.length} calls in workspace (TXT, CSV, JSON, or Audio).</p><button className="text-button" onClick={() => setView('Upload a call')}>Upload a call</button></div>
            <div className={`step-card${(metrics?.audits_awaiting_review ?? 0) > 0 || (metrics?.approved_audits ?? 0) > 0 ? ' is-done' : ''}`}><strong className="step-title"><span className="step-num">{(metrics?.audits_awaiting_review ?? 0) > 0 || (metrics?.approved_audits ?? 0) > 0 ? <Icon name="check" size={14} /> : 3}</span>Run & review audits</strong><p>{metrics?.audits_awaiting_review ?? 0} drafts awaiting human review.</p><button className="text-button" onClick={() => setView('Call Audits')}>Open Call Audits</button></div>
            <div className={`step-card${(metrics?.approved_audits ?? 0) > 0 ? ' is-done' : ''}`}><strong className="step-title"><span className="step-num">{(metrics?.approved_audits ?? 0) > 0 ? <Icon name="check" size={14} /> : 4}</span>Analytics & reports</strong><p>{metrics?.approved_audits ?? 0} approved audits in live metrics & exports.</p><button className="text-button" onClick={() => setView('Analytics')}>View Analytics</button></div>
          </div></section>
          <section className="panel"><div className="panel-heading"><div><h3>Service health</h3><p>Quick status for the services used by your workspace.</p></div><button className="date-filter" disabled={busy} onClick={() => void loadHealth()}>Refresh</button></div><div className="pill-group">{['api','worker','chroma','redis','llm'].map(name => <span className="stat-pill" key={name}><span>{name.toUpperCase()}</span><StatusPill value={health?.[name]?.status ?? 'unknown'} /></span>)}</div></section>
          {!calls.length && !documents.length && <section className="panel"><div className="panel-heading"><div><h3>Try a long fictional demo</h3><p>Load a Harborlight CRM discovery call, matching synthetic product and pricing policies, and a draft audit.</p></div><button className="primary-button" disabled={busy} onClick={() => void loadSampleData()}>{busy ? 'Loading…' : 'Load long demo'}</button></div></section>}
          <section className="section-heading"><div><h3>Quality snapshot</h3><p>Based on human-approved audits</p></div><button className="date-filter" onClick={refresh}><Icon name="refresh" size={15} /><span>Refresh metrics</span></button></section>
          <section className="kpi-grid">{[['Calls received', metrics?.calls_received ?? 0, 'trend', 'Total uploaded'],['Processed', metrics?.calls_processed ?? 0, 'done', 'Transcript ready'],['Awaiting review', metrics?.audits_awaiting_review ?? 0, 'review', 'AI drafts'],['Avg. QA score', metrics?.average_approved_score == null ? '—' : `${metrics.average_approved_score}%`, 'target', `${metrics?.approved_audits ?? 0} approved audits`]].map(([name,value,icon,caption])=><article className="kpi-card" key={String(name)}><div className="kpi-top"><span>{name}</span><span className="kpi-icon"><Icon name={String(icon)} size={16} /></span></div><strong>{value}</strong><small>{caption}</small></article>)}</section>
        </>}

        {view === 'Upload a call' && <section className="panel narrow"><h2>Upload a call</h2><p>Transcript and audio uploads enter the same canonical call pipeline.</p><div className="tab-row" role="tablist"><button role="tab" aria-selected={tab === 'transcript'} className={tab === 'transcript' ? 'selected' : ''} onClick={() => setTab('transcript')}>Transcript</button><button role="tab" aria-selected={tab === 'audio'} className={tab === 'audio' ? 'selected' : ''} onClick={() => setTab('audio')}>Audio</button></div><form onSubmit={upload} className="stack-form"><label>Choose a {tab === 'audio' ? 'WAV, MP3, or M4A' : 'TXT, CSV, or JSON'} file<input name="file" type="file" required accept={tab === 'audio' ? '.wav,.mp3,.m4a,audio/*' : '.txt,.csv,.json,text/plain,text/csv,application/json'} /></label><label>Label (optional)<input name="label" maxLength={120} placeholder="Customer, campaign or representative" /></label>{tab === 'transcript' && <small>TXT uses “Speaker: text” per line. CSV requires speaker,text and optional start,end columns. Timestamps and roles are never invented.</small>}{tab === 'audio' && <small>Audio jobs run asynchronously. Speaker identities remain unknown until reviewed.</small>}<button className="primary-button" disabled={busy}>{busy ? 'Uploading…' : 'Start processing'}</button></form></section>}

        {view === 'Calls' && <section className="panel"><div className="panel-heading"><div><h3>Calls</h3><p>{calls.length} calls in your workspace</p></div><button className="primary-button" onClick={() => setView('Upload a call')}><Icon name="plus" size={16} />Upload</button></div><div className="inline-form"><label>Source<select value={callSourceFilter} onChange={e => setCallSourceFilter(e.target.value)}><option value="">All types</option><option value="transcript">Transcript</option><option value="audio">Audio</option></select></label><label>Label<input value={filterLabel} onChange={e => setFilterLabel(e.target.value)} placeholder="Optional label" /></label><label>Start date<input type="date" value={filterStart} onChange={e => setFilterStart(e.target.value)} /></label><label>End date<input type="date" value={filterEnd} onChange={e => setFilterEnd(e.target.value)} /></label><button className="secondary-button" disabled={busy} onClick={loadCalls}>Apply filters</button></div>{calls.length ? <div className="table-scroll"><table><thead><tr><th>Call ID</th><th>Input</th><th>Label</th><th>Processing</th><th>Uploaded</th><th>Action</th></tr></thead><tbody>{calls.map(call => <tr key={call.id}><td className="mono">{call.id.slice(0,8)}…</td><td style={{ textTransform: 'capitalize' }}>{call.source_type}</td><td>{call.label || '—'}</td><td><StatusPill value={call.processing_status ?? 'ready'} /></td><td>{new Date(call.created_at).toLocaleString()}</td><td><div className="review-actions"><button className="text-button" onClick={() => openCall(call)}>Open</button><button className="text-button" disabled={busy} onClick={() => createAudit(call)}>Run audit</button><button className="text-button is-danger" disabled={busy} onClick={() => deleteCall(call.id)}>Remove</button></div></td></tr>)}</tbody></table></div> : <div className="empty-state"><strong>No calls yet</strong><p>Upload a transcript or audio recording to start a review.</p><button className="primary-button" onClick={() => setView('Upload a call')}>Upload a call</button></div>}</section>}

        {view === 'Call Audits' && <CallAuditsView audits={auditQueue} busy={busy} statusFilter={auditStatusFilter} setStatusFilter={setAuditStatusFilter} onRefresh={loadAuditQueue} onOpenCallId={id => { const found = calls.find(c => c.id === id) ?? { id, source_type: 'transcript', created_at: '' }; void openCall(found) }} />}

        {view === 'Call review' && selectedCall && <><section className="panel review-head"><div><span className="crumb">Call · {selectedCall.source_type}</span><h2>Call {selectedCall.id.slice(0,8)}</h2>{processingStatus && <p className="processing-note">{processingStatus.job_type === 'audit' ? 'Audit' : 'Processing'}: {processingStatus.stage} · {processingStatus.status}{processingStatus.attempt_count ? ` · attempt ${processingStatus.attempt_count}` : ''}{processingStatus.error ? ` · ${processingStatus.error}` : ''}</p>}</div><button className="date-filter" onClick={() => setView('Calls')}>Back to calls</button></section>{processingStatus && <JobProgressBanner job={processingStatus} busy={busy} onRetry={retryJob} onRefresh={() => { if (selectedCall) void openCall(selectedCall) }} />}{selectedCall.source_type === 'audio' && transcript?.segments?.some((s: any) => s.speaker_role === 'unknown') && <div className="alert error" role="status">Speaker roles are unassigned on this audio transcript. Use “Correct transcript” to assign <code>sales_rep</code> and <code>customer</code> roles before approving.</div>}{selectedCall.source_type === 'audio' && <section className="panel audio-panel"><h3>Call recording</h3>{audioUrl ? <audio ref={audioRef} controls src={audioUrl}>Audio playback is not supported in this browser.</audio> : <p>Audio is still processing or unavailable.</p>}</section>}<section className="review-grid"><article className="panel transcript-panel"><div className="panel-heading"><div><h3>Transcript · revision {selectedCall.transcript_revision ?? 1}</h3><p>Speaker role and timestamps are shown only when available.</p></div>{transcript?.segments?.length && <div><button className="secondary-button" onClick={() => { setEditedSegments(JSON.parse(JSON.stringify(transcript.segments))); setTranscriptEditing(!transcriptEditing); setTranscriptEditNote('') }}>{transcriptEditing ? 'Cancel edits' : 'Correct transcript'}</button><button className="text-button" onClick={loadTranscriptHistory}>Revision history</button></div>}</div>{transcriptHistory.length > 0 && <div className="score-editor"><strong>Previous transcript revisions</strong>{transcriptHistory.map((revision: any) => <p key={revision.revision}>v{revision.revision} · {revision.note} · {revision.created_at ? new Date(revision.created_at).toLocaleString() : ''}</p>)}</div>}{transcriptEditing && <div className="score-editor"><label>Correction note<input value={transcriptEditNote} onChange={e => setTranscriptEditNote(e.target.value)} placeholder="Why is this transcript being corrected?" /></label>{editedSegments.map((segment, index) => <div className="score-editor" key={segment.segment_id}><strong>{segment.segment_id}</strong><label>Speaker role<select value={segment.speaker_role} onChange={e => setEditedSegments(rows => rows.map((row, i) => i === index ? { ...row, speaker_role: e.target.value } : row))}>{['sales_rep','customer','other','unknown'].map(role => <option key={role} value={role}>{role}</option>)}</select></label><label>Transcript text<input value={segment.text} onChange={e => setEditedSegments(rows => rows.map((row, i) => i === index ? { ...row, text: e.target.value } : row))} /></label></div>)}<button className="primary-button" disabled={busy || !transcriptEditNote.trim()} onClick={saveTranscriptCorrections}>Save corrections</button></div>}{transcript?.segments?.length ? transcript.segments.map((segment: any) => <button type="button" className="transcript-segment" key={segment.segment_id} onClick={() => { if (audioRef.current && segment.start_seconds != null) { audioRef.current.currentTime = segment.start_seconds; void audioRef.current.play() } }}><span className="segment-time">{segment.start_seconds == null ? 'Time unavailable' : `${segment.start_seconds.toFixed(1)}s`}</span><span className="speaker-label">{segment.speaker_role === 'unknown' ? segment.speaker_label || 'Unknown speaker' : segment.speaker_role}</span><span className="segment-text">{segment.text}</span></button>) : <div className="empty-state">Transcript has not been created yet. Check the processing job.</div>}</article><article className="panel audit-panel"><div className="panel-heading"><div><h3>QA scorecard</h3><p>AI drafts require authorized review</p></div></div>{audits.length ? audits.map((audit: any) => <div className="audit-card" key={audit.audit_id}><div className="audit-status"><strong>{audit.status === 'approved' ? audit.reviewed_score ?? audit.result?.overall_score ?? '—' : <StatusPill value={audit.status} />}</strong><span>Scorecard v{audit.result?.scorecard_version} · transcript v{audit.transcript_revision}{audit.result?.coverage_percent != null ? ` · ${audit.result.denominator}/${audit.result.total_possible} pts (${audit.result.coverage_percent}% coverage)` : ''}</span></div>{audit.result?.provider === 'none' && <p className="error-banner">No LLM provider configured (provider: none). All criteria were marked insufficient evidence; this call was not AI-scored.</p>}{audit.result?.retrieval_warning && <p className="error-banner">Knowledge retrieval degraded: {audit.result.retrieval_warning}</p>}{audit.result?.coverage_percent != null && audit.result.coverage_percent < 50 && <p className="error-banner">Low evidence coverage: only {audit.result.coverage_percent}% of scorecard points were assessed.</p>}{audit.outdated && <p className="error-banner">Transcript changed after this audit. Run a new audit before approval.</p>}{audit.result?.criteria?.map((criterion: any) => <div className="criterion" key={criterion.criterion_id}><div><strong>{criterion.name}</strong><span>{criterion.status === 'assessed' ? `${criterion.score}/${criterion.maximum}` : criterion.status.replace('_',' ')}</span></div><p>{criterion.explanation}</p>{criterion.evidence?.map((evidence: any, i: number) => <blockquote key={i}>“{evidence.excerpt}”<small>{evidence.segment_ids?.join(', ')}</small></blockquote>)}{criterion.source_ids?.map((source: string) => <span className="source-chip" key={source}>Source {source.slice(0,8)}</span>)}</div>)}<AuditExtras audit={audit} />{!audit.outdated && <ScoreEditor audit={audit} onSave={(id, changes) => review(id, 'save_draft', changes)} disabled={busy} />}{audit.status === 'draft' && !audit.outdated && <div className="review-actions"><button className="primary-button" disabled={busy} onClick={() => review(audit.audit_id, 'approve')}>{reviewingAuditId === audit.audit_id ? 'Approving…' : 'Approve draft'}</button><button className="secondary-button" disabled={busy} onClick={() => review(audit.audit_id, 'save_draft')}>Save as draft</button></div>}</div>) : <div className="empty-state"><strong>No audit yet</strong><p>Run an audit after importing a transcript and creating a scorecard.</p></div>}<FlagList flags={audits.flatMap((audit: any) => audit.flags ?? [])} canReview={true} onDecision={reviewFlag} disabled={busy} /></article></section></>}
        {view === 'Analytics' && <AnalyticsView busy={busy} filterStart={filterStart} filterEnd={filterEnd} filterLabel={filterLabel} filterScorecard={filterScorecard} setFilterStart={setFilterStart} setFilterEnd={setFilterEnd} setFilterLabel={setFilterLabel} setFilterScorecard={setFilterScorecard} scorecards={scorecards} metrics={metrics} analyticsData={analyticsData} onRefresh={refreshAnalytics} onExport={downloadReport} />}

        {view === 'Knowledge Base' && <KnowledgeBaseView busy={busy} documents={documents} onUpload={uploadKnowledge} onRefresh={loadKnowledge} onApprove={approveDocument} onRemove={removeDocument} />}

        {view === 'Settings' && <SettingsView user={user} busy={busy} scorecards={scorecards} complianceRules={complianceRules} onRefresh={loadSettings} onCreateRule={createRule} onToggleRule={toggleRule} onCreateScorecard={createScorecardFromJson} onUpdateProfile={updateProfile} onChangePassword={changePassword} onDeleteAccount={deleteAccount} />}
        {view === 'Reports' && <section className="panel"><h2>Audit reports</h2><p>Download human approved audit records for your workspace. Use Analytics for interactive charts.</p><div className="inline-form"><label>Start date<input type="date" value={reportStart} onChange={e => setReportStart(e.target.value)} /></label><label>End date<input type="date" value={reportEnd} onChange={e => setReportEnd(e.target.value)} /></label><label>Label<input value={filterLabel} onChange={e => setFilterLabel(e.target.value)} placeholder="Optional label" /></label><button className="primary-button" disabled={busy} onClick={() => downloadReport('pdf')}>Download PDF</button><button className="secondary-button" disabled={busy} onClick={() => downloadReport('xlsx')}>Download XLSX</button></div></section>}

        {!['Overview','Analytics','Upload a call','Calls','Call Audits','Call review','Knowledge Base','Settings','Reports'].includes(view) && <section className="panel empty-state"><h2>{view}</h2><p>This workspace section is not available in the current MVP.</p></section>}
        <footer>SalesQA AI <span>·</span> Human-reviewed quality intelligence</footer>
      </div>
    </section>
  </main>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
