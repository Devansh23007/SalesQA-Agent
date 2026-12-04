type AnalyticsViewProps = {
  busy: boolean
  filterStart: string
  filterEnd: string
  filterLabel: string
  filterScorecard: string
  setFilterStart: (value: string) => void
  setFilterEnd: (value: string) => void
  setFilterLabel: (value: string) => void
  setFilterScorecard: (value: string) => void
  scorecards: any[]
  metrics: any
  analyticsData: any
  onRefresh: () => void
  onExport: (format: 'pdf' | 'xlsx') => void
}

export function AnalyticsView(props: AnalyticsViewProps) {
  const { busy, filterStart, filterEnd, filterLabel, filterScorecard, setFilterStart,
    setFilterEnd, setFilterLabel, setFilterScorecard, scorecards, metrics, analyticsData,
    onRefresh, onExport } = props

  return <>
    <section className="panel">
      <div className="panel-heading"><div><h3>Quality analytics</h3><p>Results from your own calls and human approved audits.</p></div>
        <div className="analytics-actions"><button className="secondary-button" disabled={busy} onClick={() => onExport('pdf')}>Export PDF</button><button className="secondary-button" disabled={busy} onClick={() => onExport('xlsx')}>Export XLSX</button></div>
      </div>
      <div className="inline-form">
        <label>Start date<input type="date" value={filterStart} onChange={e => setFilterStart(e.target.value)} /></label>
        <label>End date<input type="date" value={filterEnd} onChange={e => setFilterEnd(e.target.value)} /></label>
        <label>Label<input value={filterLabel} onChange={e => setFilterLabel(e.target.value)} placeholder="Optional campaign or customer" /></label>
        <label>Scorecard<select value={filterScorecard} onChange={e => setFilterScorecard(e.target.value)}><option value="">All scorecards</option>{scorecards.map(card => <option key={card.scorecard_id} value={card.scorecard_id}>{card.name} · v{card.version}</option>)}</select></label>
        <button className="primary-button" onClick={onRefresh} disabled={busy}>Apply filters</button>
        {(filterStart || filterEnd || filterLabel || filterScorecard) && <button className="text-button" onClick={() => { setFilterStart(''); setFilterEnd(''); setFilterLabel(''); setFilterScorecard('') }}>Clear</button>}
      </div>
    </section>

    <section className="analytics-grid">
      {[
        ['Calls received', metrics?.calls_received ?? 0, metrics?.calls_received ? `${Math.round(((metrics?.calls_processed ?? 0) / metrics.calls_received) * 100)}% processed` : 'No calls yet'],
        ['Calls processed', metrics?.calls_processed ?? 0, 'Canonical transcript ready'],
        ['Awaiting review', metrics?.audits_awaiting_review ?? 0, 'Drafts pending review'],
        ['Approved QA average', metrics?.average_approved_score == null ? '—' : `${metrics.average_approved_score}%`, `${metrics?.approved_audits ?? 0} approved audits`],
        ['Potential compliance flags', analyticsData?.compliance?.total_flags ?? 0, `${analyticsData?.compliance?.by_status?.confirmed ?? 0} confirmed · ${analyticsData?.compliance?.by_status?.potential ?? 0} potential`],
      ].map(([label, value, caption]) => <article className="kpi-card" key={String(label)}><span>{label}</span><strong>{value}</strong><small>{caption}</small></article>)}
    </section>

    <section className="lower-grid">
      <article className="panel"><div className="panel-heading"><div><h3>Weekly approved score trend</h3><p>Mean reviewed score across approved audits</p></div></div>
        {analyticsData?.trends?.length ? <div className="trend-bars" role="img" aria-label="Weekly approved score trend">{analyticsData.trends.map((row: any) => <div className="trend-col" key={row.period_start}><span className="trend-val">{row.average_approved_score}%</span><div className="trend-bar-wrap"><div className="trend-bar" style={{ height: `${Math.max(4, Math.min(100, row.average_approved_score))}%` }} /></div><span className="trend-lbl">{row.period_start}<br />({row.approved_audits})</span></div>)}</div> : <p className="empty-state">No approved audits in this period.</p>}
      </article>
      <article className="panel"><div className="panel-heading"><div><h3>Compliance flags</h3><p>Status and severity distribution</p></div></div>
        {analyticsData?.compliance ? <div className="bar-list"><p><strong>{analyticsData.compliance.total_flags}</strong> flags</p><small className="muted">By status</small><div className="pill-group">{Object.entries(analyticsData.compliance.by_status).map(([key, value]) => <span className="stat-pill" key={key}><span>{key}</span><strong>{String(value)}</strong></span>)}</div><small className="muted">By severity</small><div className="pill-group">{Object.entries(analyticsData.compliance.by_severity).map(([key, value]) => <span className="stat-pill" key={key}><span>{key}</span><strong>{String(value)}</strong></span>)}</div></div> : <p className="empty-state">No compliance data available.</p>}
      </article>
    </section>

    <section className="panel"><div className="panel-heading"><div><h3>Criterion performance</h3><p>Average percentage of maximum points across approved audits</p></div></div>
      {analyticsData?.criteria?.length ? <div className="bar-list">{analyticsData.criteria.map((row: any) => <div className="bar-row" key={`${row.scorecard_id}-${row.scorecard_version}-${row.criterion_id}`}><div className="bar-meta"><strong>{row.name} <small>· scorecard v{row.scorecard_version} · {row.assessed_count} samples</small></strong><span>{row.average_percent}%</span></div><div className="bar-track"><div className={`bar-fill ${row.average_percent >= 80 ? 'is-good' : row.average_percent >= 60 ? 'is-mid' : 'is-low'}`} style={{ width: `${Math.max(0, Math.min(100, row.average_percent))}%` }} /></div></div>)}</div> : <p className="empty-state">No assessed criteria in approved audits.</p>}
    </section>

    <section className="panel"><div className="panel-heading"><div><h3>Label performance</h3><p>Compare calls grouped by the optional label you assigned at upload.</p></div></div>
      {analyticsData?.labels?.length ? <div className="table-scroll"><table><thead><tr><th>Label</th><th>Calls</th><th>Processed</th><th>Approved audits</th><th>Approved score</th></tr></thead><tbody>{analyticsData.labels.map((row: any) => <tr key={row.label}><td>{row.label}</td><td>{row.calls_received}</td><td>{row.calls_processed}</td><td>{row.approved_audits}</td><td>{row.average_approved_score == null ? '—' : `${row.average_approved_score}%`}</td></tr>)}</tbody></table></div> : <p className="empty-state">Add labels to calls to see grouped results here.</p>}
    </section>
  </>
}
