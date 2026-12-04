import React, { FormEvent, useState } from 'react'
import { StatusPill } from './ui'

type SettingsViewProps = {
  user: { full_name: string; email: string }
  busy: boolean
  scorecards: any[]
  complianceRules: any[]
  onRefresh: () => void
  onCreateRule: (payload: { name: string; category: string; required_phrase: string; rule_type: string; severity: string }) => Promise<void>
  onToggleRule: (ruleId: string, isActive: boolean) => Promise<void>
  onCreateScorecard: (jsonText: string) => Promise<void>
  onUpdateProfile: (name: string) => Promise<void>
  onChangePassword: (currentPassword: string, newPassword: string) => Promise<void>
  onDeleteAccount: (password: string) => Promise<void>
}

const SCORECARD_TEMPLATE = JSON.stringify({
  name: 'Custom Call QA', total_points: 20,
  criteria: [
    { id: 'opening', name: 'Opening & Disclosure', description: 'Greets caller and gives required disclosure.', maximum: 10 },
    { id: 'closing', name: 'Closing & Next Steps', description: 'Confirms concrete follow-up date and owner.', maximum: 10 },
  ],
}, null, 2)

export function SettingsView(props: SettingsViewProps) {
  const { user, busy, scorecards, complianceRules, onRefresh, onCreateRule, onToggleRule,
    onCreateScorecard, onUpdateProfile, onChangePassword, onDeleteAccount } = props
  const [ruleName, setRuleName] = useState('')
  const [ruleCategory, setRuleCategory] = useState('compliance')
  const [rulePhrase, setRulePhrase] = useState('')
  const [ruleType, setRuleType] = useState('required')
  const [ruleSeverity, setRuleSeverity] = useState('high')
  const [cardJson, setCardJson] = useState(SCORECARD_TEMPLATE)
  const [showCardForm, setShowCardForm] = useState(false)
  const [name, setName] = useState(user.full_name)
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [deletePassword, setDeletePassword] = useState('')

  async function submitRule(event: FormEvent) {
    event.preventDefault()
    await onCreateRule({ name: ruleName, category: ruleCategory, required_phrase: rulePhrase, rule_type: ruleType, severity: ruleSeverity })
    setRuleName(''); setRulePhrase('')
  }

  async function submitScorecard(event: FormEvent) {
    event.preventDefault(); await onCreateScorecard(cardJson); setShowCardForm(false)
  }

  async function submitPassword(event: FormEvent) {
    event.preventDefault(); await onChangePassword(currentPassword, newPassword)
    setCurrentPassword(''); setNewPassword('')
  }

  async function submitDelete(event: FormEvent) {
    event.preventDefault()
    if (!window.confirm('Delete your account and all of its calls, audits, documents, and files? This cannot be undone.')) return
    await onDeleteAccount(deletePassword)
    setDeletePassword('')
  }

  return <>
    <section className="panel"><div className="panel-heading"><div><h3>Account</h3><p>Your private workspace and sign-in details.</p></div><button className="date-filter" disabled={busy} onClick={onRefresh}>Refresh</button></div>
      <form className="inline-form" onSubmit={event => { event.preventDefault(); void onUpdateProfile(name) }}><label>Name<input value={name} onChange={event => setName(event.target.value)} maxLength={160} required /></label><label>Email<input value={user.email} readOnly /></label><button className="primary-button" disabled={busy || name.trim() === user.full_name}>Save name</button></form>
      <form className="inline-form" onSubmit={submitPassword}><label>Current password<input type="password" autoComplete="current-password" value={currentPassword} onChange={event => setCurrentPassword(event.target.value)} required /></label><label>New password (12+ characters)<input type="password" autoComplete="new-password" minLength={12} value={newPassword} onChange={event => setNewPassword(event.target.value)} required /></label><button className="secondary-button" disabled={busy}>Change password</button></form>
    </section>

    <section className="panel"><div className="panel-heading"><div><h3>QA Scorecards</h3><p>Versioned rubrics used by your auditing agent. Criterion maxima must sum to total_points.</p></div><div className="analytics-actions"><button className="secondary-button" onClick={() => setShowCardForm(!showCardForm)}>{showCardForm ? 'Hide editor' : 'New scorecard'}</button></div></div>
      {showCardForm && <form onSubmit={submitScorecard} className="stack-form" style={{ marginBottom: 20, maxWidth: 640 }}><label>Scorecard JSON definition<textarea className="code-input" rows={10} value={cardJson} onChange={event => setCardJson(event.target.value)} /></label><button className="primary-button" disabled={busy}>Create scorecard version</button></form>}
      {scorecards.length ? <div className="table-scroll"><table><thead><tr><th>Name</th><th>Version</th><th>Criteria</th><th>Total points</th></tr></thead><tbody>{scorecards.map(card => <tr key={card.scorecard_id}><td><strong>{card.name}</strong></td><td>v{card.version}</td><td>{card.definition?.criteria?.length ?? 0}</td><td>{card.definition?.total_points ?? '—'}</td></tr>)}</tbody></table></div> : <p className="muted">No scorecard configured yet.</p>}
    </section>

    <section className="panel"><div className="panel-heading"><div><h3>Compliance Rules</h3><p>Required phrases must appear; prohibited phrases are flagged when spoken by the representative.</p></div></div>
      <form onSubmit={submitRule} className="inline-form"><label>Rule name<input value={ruleName} onChange={event => setRuleName(event.target.value)} placeholder="Recording disclosure" required /></label><label>Category<input value={ruleCategory} onChange={event => setRuleCategory(event.target.value)} required /></label><label>Phrase / pattern<input value={rulePhrase} onChange={event => setRulePhrase(event.target.value)} placeholder="This call may be recorded" required /></label><label>Type<select value={ruleType} onChange={event => setRuleType(event.target.value)}><option value="required">Required</option><option value="prohibited">Prohibited</option></select></label><label>Severity<select value={ruleSeverity} onChange={event => setRuleSeverity(event.target.value)}><option value="low">low</option><option value="medium">medium</option><option value="high">high</option><option value="critical">critical</option></select></label><button className="primary-button" disabled={busy}>Add rule</button></form>
      {complianceRules.length ? <div className="table-scroll"><table><thead><tr><th>Rule</th><th>Category</th><th>Type</th><th>Pattern</th><th>Severity</th><th>Status</th><th>Action</th></tr></thead><tbody>{complianceRules.map(rule => <tr key={rule.rule_id}><td><strong>{rule.name}</strong></td><td>{rule.category}</td><td>{rule.rule_type}</td><td className="mono">{rule.required_phrase}</td><td>{rule.severity}</td><td><StatusPill value={rule.is_active ? 'active' : 'disabled'} /></td><td><button className="text-button" disabled={busy} onClick={() => onToggleRule(rule.rule_id, !rule.is_active)}>{rule.is_active ? 'Disable' : 'Enable'}</button></td></tr>)}</tbody></table></div> : <p className="muted">No compliance rules configured yet.</p>}
    </section>

    <section className="panel danger-panel"><h3>Delete account</h3><p>Deleting your account removes your calls, transcripts, audits, knowledge documents, vectors, and uploaded files.</p><form className="inline-form" onSubmit={submitDelete}><label>Confirm with your password<input type="password" autoComplete="current-password" value={deletePassword} onChange={event => setDeletePassword(event.target.value)} required /></label><button className="secondary-button is-danger" disabled={busy}>Delete account</button></form></section>
  </>
}
