import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FiDownload, FiEye, FiRefreshCw } from 'react-icons/fi';
import { adminFileUrl, adminGet, adminPost } from '../../services/adminApi';

const STATUS_LABELS = {
  payment_approved: 'Payment verified - review needed',
  awaiting_publication_approval: 'Approved - ready to publish',
  published: 'Published',
};

const DETAIL_GROUPS = [
  {
    title: 'Tender and site',
    fields: [
      ['work_category', 'Tender category'],
      ['tender_type', 'Tender type'],
      ['description', 'Summary'],
      ['project_name', 'Project'],
      ['project_location', 'Location'],
      ['site_address', 'Site address'],
      ['department_division', 'Department / division'],
      ['contact_person', 'Contact person'],
      ['contact_email', 'Contact email'],
      ['contact_number', 'Contact number'],
    ],
  },
  {
    title: 'Scope and specifications',
    fields: [
      ['scope_category', 'Service / contract model'],
      ['detailed_work_description', 'Detailed scope'],
      ['breakdown_response_requirements', 'Breakdown response'],
      ['technical_specifications', 'Technical specifications'],
      ['safety_requirements', 'Safety requirements'],
      ['inspection_requirements', 'Inspection requirements'],
      ['minimum_experience', 'Minimum experience'],
      ['technical_manpower', 'Technical manpower'],
      ['other_eligibility', 'Eligibility criteria'],
      ['required_licences', 'Required licences'],
      ['required_certifications', 'Required certifications'],
      ['required_documents', 'Bidder documents required'],
    ],
  },
  {
    title: 'Commercial terms and dates',
    fields: [
      ['estimated_value', 'Estimated value'],
      ['tender_fee', 'Tender fee'],
      ['emd_amount', 'EMD amount'],
      ['contract_duration', 'Contract duration'],
      ['payment_terms', 'Payment terms'],
      ['commercial_conditions', 'Commercial conditions'],
      ['publication_date', 'Planned publication date'],
      ['document_download_start', 'Document download start'],
      ['document_download_end', 'Document download end'],
      ['pre_bid_meeting', 'Pre-bid meeting'],
      ['clarification_deadline', 'Clarification deadline'],
      ['bid_submission_start', 'Bid submission start'],
      ['bid_submission_deadline', 'Bid submission deadline'],
      ['technical_bid_opening', 'Technical bid opening'],
      ['financial_bid_opening', 'Financial bid opening'],
      ['general_terms', 'General terms'],
      ['special_conditions', 'Special conditions'],
      ['contract_conditions', 'Contract conditions'],
    ],
  },
];

function displayValue(value) {
  if (Array.isArray(value)) return value.length ? value.join(', ') : '—';
  if (value === null || value === undefined || value === '') return '—';
  return String(value).replace('T', ' ').slice(0, 1000);
}

export function TenderDetails({ detail }) {
  const { tender, organisation, equipment, attachments, payment, status_history: history } = detail;
  return (
    <div className="admin-publication-detail">
      <section className="admin-publication-detail-header">
        <div>
          <span>{tender.tender_reference}</span>
          <h2>{tender.tender_title}</h2>
          <p>{organisation.organisation_name} · {tender.status.replaceAll('_', ' ')}</p>
        </div>
        <span className="admin-status">{STATUS_LABELS[tender.status] || tender.status}</span>
      </section>

      {DETAIL_GROUPS.map((group) => (
        <section className="admin-publication-section" key={group.title}>
          <h3>{group.title}</h3>
          <dl>
            {group.fields.map(([field, label]) => (
              <div key={field}><dt>{label}</dt><dd>{displayValue(tender[field])}</dd></div>
            ))}
          </dl>
        </section>
      ))}

      <section className="admin-publication-section">
        <h3>Equipment and scope</h3>
        {equipment.length ? equipment.map((item) => (
          <article className="admin-publication-equipment" key={item.id}>
            <strong>{item.equipment_type} · {item.quantity} unit(s)</strong>
            <p>Make / model: {displayValue([item.manufacturer, item.model].filter(Boolean).join(' '))}</p>
            <p>Capacity: {displayValue(item.rated_capacity)} · Floors / stops: {displayValue(item.floors_stops)}</p>
            <p>Installation year: {displayValue(item.installation_year)} · Condition: {displayValue(item.existing_condition)}</p>
          </article>
        )) : <p>No equipment details submitted.</p>}
      </section>

      <section className="admin-publication-section">
        <h3>Uploaded tender documents</h3>
        {attachments.length ? attachments.map((attachment) => (
          <article className="admin-publication-file" key={attachment.id}>
            <div><strong>{attachment.title}</strong><span>{attachment.category || 'Supporting document'} · {displayValue(attachment.uploaded_at)}</span></div>
            <a href={adminFileUrl(attachment.preview_url)} target="_blank" rel="noreferrer"><FiEye /> Preview</a>
            <a href={adminFileUrl(attachment.download_url)}><FiDownload /> Download</a>
          </article>
        )) : <p>No tender attachments submitted.</p>}
      </section>

      <section className="admin-publication-section">
        <h3>Payment proof</h3>
        {payment ? (
          <div className="admin-publication-payment">
            <p><strong>Status:</strong> {payment.status.replaceAll('_', ' ')}</p>
            <p><strong>Amount:</strong> ₹{payment.paid_amount || '—'} / ₹{payment.approved_charge_amount || payment.charge_amount}</p>
            <p><strong>Method / UTR:</strong> {displayValue(payment.payment_method)} / {displayValue(payment.utr_reference)}</p>
            <p><strong>Payment date:</strong> {displayValue(payment.payment_date)}</p>
            <p><strong>Admin remarks:</strong> {displayValue(payment.remarks)}</p>
            {payment.payment_screenshot_url ? (
              <div className="admin-publication-file">
                <strong>Payment screenshot</strong>
                <a href={adminFileUrl(payment.payment_screenshot_url)} target="_blank" rel="noreferrer"><FiEye /> Preview</a>
                <a href={adminFileUrl(payment.payment_screenshot_download_url)}><FiDownload /> Download</a>
              </div>
            ) : <p>No payment proof submitted.</p>}
            {payment.receipt_url && (
              <div className="admin-publication-file">
                <strong>Payment receipt</strong>
                <a href={adminFileUrl(payment.receipt_url)} target="_blank" rel="noreferrer"><FiEye /> Preview</a>
                <a href={adminFileUrl(payment.receipt_download_url)}><FiDownload /> Download</a>
              </div>
            )}
          </div>
        ) : <p>No payment record found. <Link to="/admin/payments">Open payment verification</Link></p>}
      </section>

      <section className="admin-publication-section">
        <h3>Status history</h3>
        {history.length ? history.map((entry) => (
          <p key={entry.id}>
            {entry.from_status || 'created'} → {entry.to_status.replaceAll('_', ' ')}
            {' · '}{displayValue(entry.created_at)}
            {entry.remarks ? ` · ${entry.remarks}` : ''}
          </p>
        )) : <p>No status changes recorded.</p>}
      </section>
    </div>
  );
}

export default function TenderPublicationReviewPage() {
  const [tenders, setTenders] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [remarks, setRemarks] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [busyAction, setBusyAction] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams();
    if (search.trim()) params.set('search', search.trim());
    if (statusFilter) params.set('status', statusFilter);
    const query = params.toString();
    setIsLoading(true);
    setError('');
    adminGet(`/admin/publications/${query ? `?${query}` : ''}`)
      .then((data) => {
        if (active) setTenders(Array.isArray(data) ? data : data.results || []);
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load publication review records.');
      })
      .finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, [search, statusFilter, refreshKey]);

  useEffect(() => {
    let active = true;
    if (!selectedId) {
      setDetail(null);
      return () => { active = false; };
    }
    setIsDetailLoading(true);
    setError('');
    adminGet(`/admin/tenders/${selectedId}/`)
      .then((data) => { if (active) setDetail(data); })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load tender details.');
      })
      .finally(() => { if (active) setIsDetailLoading(false); });
    return () => { active = false; };
  }, [selectedId, refreshKey]);

  async function reviewTender(action) {
    if (!detail || busyAction) return;
    const reason = remarks.trim();
    if (['hold', 'reject'].includes(action) && !reason) {
      setError('Add a reason before holding or rejecting this tender.');
      return;
    }
    setBusyAction(true);
    setError('');
    setMessage('');
    try {
      await adminPost(`/admin/tenders/${detail.tender.id}/publication-action/`, {
        action,
        remarks: reason,
      });
      setRemarks('');
      setMessage(action === 'publish'
        ? 'Tender published successfully.'
        : action === 'approve_for_publication'
          ? 'Tender review approved. It is now ready to publish.'
          : action === 'hold'
            ? 'Tender review put on hold.'
            : 'Tender rejected.');
      setRefreshKey((key) => key + 1);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not update tender publication status.');
    } finally {
      setBusyAction(false);
    }
  }

  const selectedTender = tenders.find((tender) => tender.id === selectedId);
  const paymentApproved = detail?.payment?.status === 'approved';
  const canApprove = detail?.tender.status === 'payment_approved' && paymentApproved;
  const canPublish = detail?.tender.status === 'awaiting_publication_approval' && paymentApproved;

  return (
    <div className="admin-page">
      <div className="admin-page-heading">
        <div>
          <nav className="admin-breadcrumb" aria-label="Breadcrumb"><span>Administration</span><b>/</b><strong>Tender Publication Review</strong></nav>
          <h1>Tender Publication Review</h1>
          <p>Review submitted tender details, equipment, uploaded proof and payment status before approving and publishing.</p>
        </div>
        <button type="button" className="admin-publication-refresh" onClick={() => setRefreshKey((key) => key + 1)} disabled={isLoading}>
          <FiRefreshCw /> Refresh
        </button>
      </div>

      {error && <div className="admin-state admin-state--error">{error}</div>}
      {message && <div className="admin-state">{message}</div>}

      <section className="admin-panel admin-publication-filters">
        <label>
          <span>Search tenders</span>
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Tender reference, title or organisation" />
        </label>
        <label>
          <span>Review status</span>
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="">All publication records</option>
            <option value="payment_approved">Payment verified - review needed</option>
            <option value="awaiting_publication_approval">Approved - ready to publish</option>
            <option value="published">Published</option>
          </select>
        </label>
      </section>

      <section className="admin-panel">
        <header><h2>Tenders ready for publication review</h2><Link to="/admin/payments">Review submitted payments</Link></header>
        <div className="admin-table-wrap">
          <table className="admin-table admin-table--wide">
            <thead><tr><th>Tender reference / title</th><th>Organisation</th><th>Category</th><th>Status</th><th>Updated</th><th>Review</th></tr></thead>
            <tbody>
              {tenders.map((tender) => (
                <tr key={tender.id} className={selectedId === tender.id ? 'admin-publication-row--selected' : ''}>
                  <td><strong>{tender.tender_reference}</strong><small>{tender.tender_title}</small></td>
                  <td>{tender.organisation_name}</td>
                  <td>{tender.work_category}</td>
                  <td><span className="admin-status">{STATUS_LABELS[tender.status] || tender.status.replaceAll('_', ' ')}</span></td>
                  <td>{tender.updated_at?.slice(0, 10) || '—'}</td>
                  <td><button type="button" onClick={() => { setSelectedId(tender.id); setMessage(''); }}>View details</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!isLoading && !tenders.length && <div className="admin-empty">No tenders match this publication status or search.</div>}
          {isLoading && <div className="admin-empty">Loading publication records…</div>}
        </div>
      </section>

      {selectedId && (
        <section className="admin-panel admin-publication-review-panel">
          <header>
            <h2>{selectedTender?.tender_reference || 'Tender review details'}</h2>
            <button type="button" onClick={() => { setSelectedId(null); setDetail(null); }}>Close details</button>
          </header>
          {isDetailLoading && <div className="admin-empty">Loading tender details…</div>}
          {detail && (
            <>
              <TenderDetails detail={detail} />
              <div className="admin-publication-actions">
                <label>
                  <span>Review remarks {canApprove || canPublish ? '(optional)' : '(required for hold or reject)'}</span>
                  <textarea rows="3" value={remarks} onChange={(event) => setRemarks(event.target.value)} placeholder="Add review notes or reason for holding / rejecting." />
                </label>
                <div>
                  {canApprove && <button type="button" disabled={busyAction} onClick={() => reviewTender('approve_for_publication')}>Approve for publication</button>}
                  {canPublish && <button type="button" disabled={busyAction} onClick={() => reviewTender('publish')}>Publish tender</button>}
                  {(canApprove || canPublish) && (
                    <>
                      <button type="button" className="admin-publication-secondary-action" disabled={busyAction || !remarks.trim()} onClick={() => reviewTender('hold')}>Hold</button>
                      <button type="button" className="admin-publication-danger-action" disabled={busyAction || !remarks.trim()} onClick={() => reviewTender('reject')}>Reject</button>
                    </>
                  )}
                  {!paymentApproved && <p>Payment is not verified yet. <Link to="/admin/payments">Open payment verification</Link> before publication approval.</p>}
                  {detail.tender.status === 'published' && <p>This tender is already published.</p>}
                  {busyAction && <span>Saving review…</span>}
                </div>
              </div>
            </>
          )}
        </section>
      )}
    </div>
  );
}
