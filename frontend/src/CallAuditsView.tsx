import React, { useState } from 'react'
import { StatusPill } from './ui'

type CallAuditsViewProps = {
  audits: any[]
  busy: boolean
  statusFilter: string
  setStatusFilter: (v: string) => void
  onRefresh: (status?: string) => void
  onOpenCallId: (callId: string) => void
}

export function CallAuditsView({ audits, busy, statusFilter, setStatusFilter, onRefresh, onOpenCallId }: CallAuditsViewProps) {
  const [localFilter, setLocalFilter] = useState(statusFilter)

  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h3>Audit review queue</h3>
          <p>AI-generated draft audits waiting for human review, plus approved and rejected records.</p>
        </div>
        <div className="analytics-actions">
          <select
            aria-label="Filter audits by status"
            value={localFilter}
            onChange={e => {
              const val = e.target.value
              setLocalFilter(val)
              setStatusFilter(val)
              onRefresh(val)
            }}
          >
            <option value="">All statuses</option>
            <option value="draft">Drafts (awaiting review)</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
          <button className="date-filter" disabled={busy} onClick={() => onRefresh(localFilter)}>Refresh</button>
        </div>
      </div>

      {audits.length ? (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Audit</th>
                <th>Call</th>
                <th>Status</th>
                <th>Scorecard</th>
                <th>Coverage</th>
                <th>Score</th>
                <th>Created</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {audits.map(audit => {
                const score = audit.reviewed_score ?? audit.overall_score
                return (
                  <tr key={audit.audit_id}>
                    <td className="mono">{audit.audit_id.slice(0, 8)}…</td>
                    <td className="mono">{audit.call_id.slice(0, 8)}… ({audit.source_type})</td>
                    <td>
                      <StatusPill value={audit.provider === 'none' ? 'not scored (no LLM)' : audit.status} extra={audit.outdated ? ' · outdated' : ''} />
                    </td>
                    <td>v{audit.scorecard_version}</td>
                    <td>{audit.coverage_percent == null ? '—' : `${audit.coverage_percent}%`}</td>
                    <td><strong>{score == null ? '—' : `${score}%`}</strong></td>
                    <td>{audit.created_at ? new Date(audit.created_at).toLocaleString() : '—'}</td>
                    <td>
                      <button className="text-button" onClick={() => onOpenCallId(audit.call_id)}>
                        {audit.status === 'draft' ? 'Review draft' : 'Inspect'}
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty-state">
          <strong>No audits match this filter</strong>
          <p>Go to Calls and click “Run audit” on a processed transcript to create a draft audit.</p>
        </div>
      )}
    </section>
  )
}
