import React from 'react'

type AnalyticsViewProps = {
  userRole: string
  busy: boolean
  filterStart: string
  filterEnd: string
  filterTeam: string
  filterRep: string
  setFilterStart: (v: string) => void
  setFilterEnd: (v: string) => void
  setFilterTeam: (v: string) => void
  setFilterRep: (v: string) => void
  teams: any[]
  representatives: any[]
  metrics: any
  analyticsData: any
  onRefresh: () => void
  onExport: (format: 'pdf' | 'xlsx') => void
}

export function AnalyticsView(props: AnalyticsViewProps) {
  const {
    userRole, busy, filterStart, filterEnd, filterTeam, filterRep,
    setFilterStart, setFilterEnd, setFilterTeam, setFilterRep,
    teams, representatives, metrics, analyticsData, onRefresh, onExport,
  } = props

  return (
    <>
      <section className="panel form-panel">
        <div className="panel-heading">
          <div>
            <h3>Performance analytics</h3>
            <p>Only human-approved audits contribute to quality scores.</p>
          </div>
          <div className="analytics-actions">
            <button className="secondary-button" disabled={busy} onClick={() => onExport('pdf')}>Export PDF</button>
            <button className="secondary-button" disabled={busy} onClick={() => onExport('xlsx')}>Export XLSX</button>
          </div>
        </div>
        <div className="inline-form report-filter">
          <label>Start date<input type="date" value={filterStart} onChange={e => setFilterStart(e.target.value)} /></label>
          <label>End date<input type="date" value={filterEnd} onChange={e => setFilterEnd(e.target.value)} /></label>
          {userRole !== 'sales_manager' && (
            <label>Team
              <select value={filterTeam} onChange={e => setFilterTeam(e.target.value)}>
                <option value="">All permitted teams</option>
                {teams.map(team => <option key={team.team_id} value={team.team_id}>{team.name}</option>)}
              </select>
            </label>
          )}
          <label>Representative
            <select value={filterRep} onChange={e => setFilterRep(e.target.value)}>
              <option value="">All permitted representatives</option>
              {representatives.filter(rep => !filterTeam || rep.team_id === filterTeam).map(rep => (
                <option key={rep.representative_id} value={rep.representative_id}>{rep.name}</option>
              ))}
            </select>
          </label>
          <button className="primary-button" onClick={onRefresh} disabled={busy}>Apply filters</button>
          {(filterStart || filterEnd || filterTeam || filterRep) && (
            <button className="text-button" onClick={() => { setFilterStart(''); setFilterEnd(''); setFilterTeam(''); setFilterRep('') }}>
              Clear
            </button>
          )}
        </div>
      </section>

      <section className="analytics-grid">
        {[
          ['Calls received', metrics?.calls_received ?? 0, metrics?.calls_received ? `${Math.round(((metrics?.calls_processed ?? 0) / metrics.calls_received) * 100)}% processed` : 'No calls yet'],
          ['Calls processed', metrics?.calls_processed ?? 0, 'Canonical transcript ready'],
          ['Awaiting review', metrics?.audits_awaiting_review ?? 0, 'AI drafts pending sign-off'],
          ['Approved QA avg', metrics?.average_approved_score == null ? '—' : `${metrics.average_approved_score}%`, `${metrics?.approved_audits ?? 0} approved audits`],
          ['Compliance flags', analyticsData?.compliance?.total_flags ?? 0, `${analyticsData?.compliance?.by_status?.confirmed ?? 0} confirmed · ${analyticsData?.compliance?.by_status?.potential ?? 0} potential`],
        ].map(([label, value, caption]) => (
          <article className="kpi-card" key={String(label)}>
            <span>{label}</span>
            <strong>{value}</strong>
            <small>{caption}</small>
          </article>
        ))}
      </section>

      <section className="lower-grid">
        <article className="panel table-panel">
          <div className="panel-heading"><div><h3>Weekly approved score trend</h3><p>Mean reviewed score across approved audits</p></div></div>
          {analyticsData?.trends?.length ? (
            <div className="trend-bars" role="img" aria-label="Weekly approved score trend">
              {analyticsData.trends.map((row: any) => (
                <div className="trend-col" key={row.period_start}>
                  <span className="trend-val">{row.average_approved_score}%</span>
                  <div className="trend-bar-wrap">
                    <div
                      className="trend-bar"
                      style={{ height: `${Math.max(4, Math.min(100, row.average_approved_score))}%` }}
                      title={`${row.period_start}: ${row.average_approved_score}% (${row.approved_audits} audits)`}
                    />
                  </div>
                  <span className="trend-lbl">{row.period_start}<br />({row.approved_audits})</span>
                </div>
              ))}
            </div>
          ) : <p className="empty-state">No approved audits in this period.</p>}
        </article>

        <article className="panel table-panel">
          <div className="panel-heading"><div><h3>Compliance flag breakdown</h3><p>Status and severity distribution</p></div></div>
          {analyticsData?.compliance ? (
            <div className="bar-list">
              <p><strong>{analyticsData.compliance.total_flags}</strong> total flags in the selected period</p>
              <div>
                <small className="muted">By review status</small>
                <div className="pill-group">
                  {Object.entries(analyticsData.compliance.by_status).length
                    ? Object.entries(analyticsData.compliance.by_status).map(([key, value]) => (
                        <span className="stat-pill" key={`s-${key}`}><span>{key}</span><strong>{String(value)}</strong></span>
                      ))
                    : <span className="muted">None</span>}
                </div>
              </div>
              <div>
                <small className="muted">By severity</small>
                <div className="pill-group">
                  {Object.entries(analyticsData.compliance.by_severity).length
                    ? Object.entries(analyticsData.compliance.by_severity).map(([key, value]) => (
                        <span className="stat-pill" key={`sev-${key}`}><span>{key}</span><strong>{String(value)}</strong></span>
                      ))
                    : <span className="muted">None</span>}
                </div>
              </div>
            </div>
          ) : <p className="empty-state">Choose filters and apply to load compliance data.</p>}
        </article>
      </section>

      <section className="panel table-panel">
        <div className="panel-heading"><div><h3>Criterion performance</h3><p>Average percentage of maximum points across approved audits</p></div></div>
        {analyticsData?.criteria?.length ? (
          <div className="bar-list">
            {analyticsData.criteria.map((row: any) => {
              const tone = row.average_percent >= 80 ? 'is-good' : row.average_percent >= 60 ? 'is-mid' : 'is-low'
              return (
                <div className="bar-row" key={`${row.scorecard_id}-${row.scorecard_version}-${row.criterion_id}`}>
                  <div className="bar-meta">
                    <strong>{row.name} <small>· scorecard v{row.scorecard_version} · {row.assessed_count} samples</small></strong>
                    <span>{row.average_percent}%</span>
                  </div>
                  <div className="bar-track"><div className={`bar-fill ${tone}`} style={{ width: `${Math.max(0, Math.min(100, row.average_percent))}%` }} /></div>
                </div>
              )
            })}
          </div>
        ) : <p className="empty-state">No assessed criteria in approved audits.</p>}
      </section>

      <section className="panel table-panel">
        <div className="panel-heading"><div><h3>Representative performance</h3><p>Quality averages paired with call volume</p></div></div>
        {analyticsData?.representatives?.length ? (
          <div className="table-scroll">
            <table>
              <thead><tr><th>Representative</th><th>Calls</th><th>Processed</th><th>Approved audits</th><th>Avg coverage</th><th>Approved score</th></tr></thead>
              <tbody>
                {analyticsData.representatives.map((row: any) => (
                  <tr key={row.representative_id}>
                    <td>{row.name}</td>
                    <td>{row.calls_received}</td>
                    <td>{row.calls_processed}</td>
                    <td>{row.approved_audits}</td>
                    <td>{row.average_coverage_percent == null ? '—' : `${row.average_coverage_percent}%`}</td>
                    <td>
                      {row.average_approved_score == null ? '—' : (
                        <div className="bar-meta">
                          <span>{row.average_approved_score}%</span>
                          <div className="bar-track" style={{ width: '90px' }}>
                            <div
                              className={`bar-fill ${row.average_approved_score >= 80 ? 'is-good' : row.average_approved_score >= 60 ? 'is-mid' : 'is-low'}`}
                              style={{ width: `${Math.max(0, Math.min(100, row.average_approved_score))}%` }}
                            />
                          </div>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="empty-state">No representative data in this period.</p>}
      </section>
    </>
  )
}
