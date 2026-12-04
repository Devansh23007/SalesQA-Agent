import { FormEvent } from 'react'
import { StatusPill } from './ui'

type KnowledgeBaseViewProps = {
  busy: boolean
  documents: any[]
  onUpload: (event: FormEvent<HTMLFormElement>) => void
  onRefresh: () => void
  onApprove: (id: string) => void
  onRemove: (id: string, name: string) => void
}

function dateLabel(value?: string | null) {
  return value ? new Date(value).toLocaleDateString() : 'No limit'
}

export function KnowledgeBaseView({ busy, documents, onUpload, onRefresh, onApprove, onRemove }: KnowledgeBaseViewProps) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <div><h3>Knowledge Base</h3><p>Only approved documents inside their effective dates are used for audit retrieval.</p></div>
        <button className="date-filter" disabled={busy} onClick={onRefresh}>Refresh</button>
      </div>
      <form onSubmit={onUpload} className="inline-form">
        <label>Document<input name="file" type="file" accept=".pdf,.docx,.txt" required /></label>
        <label>Category<input name="category" placeholder="product, SOP, compliance" maxLength={80} required /></label>
        <label>Version<input name="version" placeholder="1.0" maxLength={40} required /></label>
        <label>Effective from<input name="effective_from" type="datetime-local" /></label>
        <label>Effective to<input name="effective_to" type="datetime-local" /></label>
        <button className="primary-button" disabled={busy}>Upload</button>
      </form>
      <div className="table-scroll"><table>
        <thead><tr><th>Document</th><th>Category</th><th>Version</th><th>Effective dates</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>{documents.map(doc => <tr key={doc.document_id}>
          <td><strong>{doc.name}</strong></td><td>{doc.category}</td><td>{doc.version}</td>
          <td>{dateLabel(doc.effective_from)} – {dateLabel(doc.effective_to)}</td>
          <td><StatusPill value={doc.status} /></td>
          <td><div className="review-actions">
            {doc.status !== 'rejected' && !doc.indexed_at
              ? <button className="text-button" disabled={busy} onClick={() => onApprove(doc.document_id)}>{doc.status === 'pending' ? 'Approve & index' : 'Retry indexing'}</button>
              : doc.indexed_at ? <StatusPill value="indexed" /> : <span>—</span>}
            <button className="text-button is-danger" disabled={busy} onClick={() => onRemove(doc.document_id, doc.name)}>Remove</button>
          </div></td>
        </tr>)}</tbody>
      </table>{!documents.length && <div className="empty-state"><strong>No knowledge documents</strong><p>Upload an approved policy, product guide, or standard operating procedure to support audits.</p></div>}</div>
    </section>
  )
}
