import { useCallback, useEffect, useMemo, useState } from 'react';
import { FiAlertCircle, FiArrowLeft, FiArrowRight, FiCheckCircle, FiClock, FiDownload, FiFileText, FiLock, FiRefreshCw, FiSearch, FiUnlock, FiX } from 'react-icons/fi';
import InvestorProfileAvatar from '../../Investor/components/InvestorProfileAvatar';
import { organisationDownload, organisationGet, organisationUpload, organisationWrite } from '../../shared/auth/organisationApi';
import { apiFileUrl } from '../../config/env';

const FINANCIAL_DECISIONS = [
  ['pending', 'Pending'],
  ['under_review', 'Under review'],
  ['further_review', 'Further review'],
  ['responsive', 'Financially responsive'],
  ['non_responsive', 'Financially non-responsive'],
];

const COMPANY_VERIFICATION_LABELS = {
  not_submitted: 'Not submitted to Admin',
  pending: 'Pending Admin review',
  under_review: 'Under Admin review',
  verified: 'Admin verified',
  rejected: 'Rejected by Admin',
};

function errorText(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
}

function dateLabel(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('en-IN');
}

function money(value) {
  if (value === null || value === undefined || value === '') return '—';
  const amount = Number(value);
  return Number.isFinite(amount)
    ? `₹${amount.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : '—';
}

function PageHeading({ eyebrow, title, description, children }) {
  return (
    <header className="organisation-evaluation-heading">
      <div>
        <span className="organisation-evaluation-eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {children}
    </header>
  );
}

function MetricCard({ label, value, detail, icon: Icon }) {
  return (
    <article className="organisation-evaluation-metric">
      <span className="organisation-evaluation-metric-icon"><Icon aria-hidden="true" /></span>
      <div><span>{label}</span><strong>{value ?? 0}</strong>{detail && <small>{detail}</small>}</div>
    </article>
  );
}

function StatusPill({ value, labels = {} }) {
  const label = labels[value] || String(value || 'Pending').replaceAll('_', ' ');
  const tone = ['qualified', 'responsive', 'resolved', 'compliant', 'verified'].includes(value)
    ? 'success'
    : ['disqualified', 'non_responsive', 'non_compliant'].includes(value)
      ? 'danger'
      : ['clarification_requested', 'further_review', 'under_review'].includes(value)
        ? 'warning'
        : 'neutral';
  return <span className={`organisation-evaluation-status is-${tone}`}>{label}</span>;
}

function BidderHeading({ bid }) {
  return (
    <div className="organisation-evaluation-bidder">
      {bid?.bidder_profile_image_url && (
        <InvestorProfileAvatar
          profile={{ has_profile_image: true }}
          name={bid.bidder_name}
          className="organisation-bidder-avatar"
          imageEndpoint={bid.bidder_profile_image_url}
          getImage={organisationGet}
          downloadImage={organisationDownload}
        />
      )}
      <span><strong>{bid?.bidder_company_name || bid?.bidder_name || 'Bidder'}</strong><small>{bid?.bidder_name}</small></span>
    </div>
  );
}

function TenderPicker({ tenders, selected, onChange, loading }) {
  return (
    <label className="organisation-evaluation-tender-picker">
      <span>Choose tender</span>
      <select value={selected} onChange={(event) => onChange(event.target.value)} disabled={loading || !tenders.length}>
        {!tenders.length && <option value="">No tenders available</option>}
        {tenders.map((tender) => (
          <option value={tender.id} key={tender.id}>
            {tender.tender_reference} · {tender.tender_title}
          </option>
        ))}
      </select>
    </label>
  );
}

function Message({ kind = 'info', children, onDismiss }) {
  if (!children) return null;
  const Icon = kind === 'error' ? FiAlertCircle : kind === 'success' ? FiCheckCircle : FiClock;
  return (
    <div className={`organisation-evaluation-message is-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      <Icon aria-hidden="true" /><span>{children}</span>
      {onDismiss && <button type="button" aria-label="Dismiss message" onClick={onDismiss}><FiX /></button>}
    </div>
  );
}

function DocumentLink({ title, name, previewUrl, downloadUrl, metadata }) {
  return (
    <article className="organisation-evaluation-document">
      <span className="organisation-evaluation-document-icon"><FiFileText /></span>
      <div className="organisation-evaluation-document-main">
        <strong>{title || name || 'Document'}</strong>
        <small>{[name, metadata].filter(Boolean).join(' · ') || 'Securely submitted document'}</small>
      </div>
      <div className="organisation-evaluation-document-actions">
        {previewUrl && <a href={apiFileUrl(previewUrl)} target="_blank" rel="noreferrer">Preview</a>}
        {downloadUrl && <a href={apiFileUrl(downloadUrl)}>Download</a>}
      </div>
    </article>
  );
}

function TechnicalBidDetail({ detail, loading, onClose }) {
  if (loading || !detail) {
    return <aside className="organisation-evaluation-detail"><p className="organisation-evaluation-empty">Loading application evidence…</p></aside>;
  }

  const bid = detail.bid;
  const declarationItems = Object.entries(bid.application_data?.declarations || {});
  const documentItems = bid.documents || [];
  const profileDocuments = detail.company_profile?.documents || [];
  const requiredDocuments = bid.required_documents_status || [];
  const profile = detail.company_profile;
  const requirements = detail.tender?.requirements || {};
  const bidderHistory = detail.bidder_history || {};
  const declarationLabel = (value) => (
    value === true || value === 'yes' || value === 'confirmed'
      ? 'Confirmed'
      : value === false || value === 'no' || value === 'not_confirmed'
        ? 'Not confirmed'
        : String(value || 'Not provided')
  );
  const requirementGroups = [
    ['Eligibility', [...(requirements.eligibility || []), ...(requirements.documents || [])]],
    ['Experience', requirements.experience || []],
    ['Technical capability', requirements.technical || []],
  ].filter(([, items]) => items.length);

  return (
    <aside className="organisation-evaluation-detail">
      <div className="organisation-evaluation-detail-heading">
        <button type="button" className="organisation-evaluation-back" onClick={onClose}><FiArrowLeft /> All applications</button>
        <span className="organisation-evaluation-reference">{bid.bid_reference}</span>
        <BidderHeading bid={bid} />
        <div className="organisation-evaluation-detail-meta">
          <span>Submitted {dateLabel(bid.submission_time)}</span>
          <StatusPill value={profile?.verification_status || 'not_submitted'} labels={COMPANY_VERIFICATION_LABELS} />
        </div>
      </div>

      <section className="organisation-evaluation-section">
        <div className="organisation-evaluation-section-title"><div><span>01</span><h2>Company profile & Admin verification</h2></div></div>
        {profile ? (
          <>
          <div className="organisation-evaluation-verification-summary">
            <div><small>Company profile status</small><StatusPill value={profile.verification_status} labels={COMPANY_VERIFICATION_LABELS} /></div>
            <p>{profile.verification_remarks || 'Verification status is managed by Admin. Organisation users can view the status and documents only.'}</p>
          </div>
          <div className="organisation-evaluation-profile-grid">
            {[
              ['Legal name', profile.legal_company_name],
              ['Registration no.', profile.registration_number],
              ['Business type', profile.business_type],
              ['PAN', profile.pan_number],
              ['GSTIN', profile.gst_number],
              ['Registered address', profile.registered_address],
              ['Office address', profile.office_address],
              ['State / district', [profile.state, profile.district].filter(Boolean).join(' · ')],
              ['City / PIN', [profile.city, profile.pin_code].filter(Boolean).join(' · ')],
              ['Representative', profile.authorised_representative],
              ['Designation', profile.designation],
              ['Experience', profile.previous_experience],
              ['Technical capabilities', profile.technical_capabilities],
              ['Relevant certifications', profile.relevant_certifications],
            ].map(([label, value]) => <div key={label}><small>{label}</small><strong>{value || 'Not provided'}</strong></div>)}
          </div>
          </>
        ) : <p className="organisation-evaluation-empty">No company profile was saved with this application.</p>}
        {profileDocuments.length > 0 && (
          <div className="organisation-evaluation-document-list">
            <h3>Company verification documents <span>Read-only · Admin-managed status</span></h3>
            {profileDocuments.map((document) => (
              <DocumentLink
                key={document.id}
                title={document.title || document.document_type}
                name={document.file_name}
                previewUrl={document.preview_url}
                downloadUrl={document.download_url}
                metadata={[
                  document.is_current ? 'Current document' : 'Previous version',
                  COMPANY_VERIFICATION_LABELS[document.status] || document.status.replaceAll('_', ' '),
                  document.reviewed_by_name && `Reviewed by ${document.reviewed_by_name}`,
                  document.reviewed_at && `Reviewed ${dateLabel(document.reviewed_at)}`,
                  document.expiry_date && `Expires ${document.expiry_date}`,
                  document.remarks,
                ].filter(Boolean).join(' · ')}
              />
            ))}
          </div>
        )}
        {!profileDocuments.length && <p className="organisation-evaluation-empty">No company verification documents are on file.</p>}
      </section>

      <section className="organisation-evaluation-section">
        <div className="organisation-evaluation-section-title"><div><span>02</span><h2>Bidder history</h2></div><p>Platform-wide totals; other tender and organisation details are not shown.</p></div>
        <div className="organisation-evaluation-history-facts">
          {[
            ['Applications submitted', bidderHistory.applications],
            ['Awards received', bidderHistory.awards],
            ['Contracts', bidderHistory.contracts],
            ['Completed contracts', bidderHistory.completed_contracts],
          ].map(([label, value]) => <div key={label}><strong>{value ?? 0}</strong><span>{label}</span></div>)}
        </div>
      </section>

      <section className="organisation-evaluation-section">
        <div className="organisation-evaluation-section-title"><div><span>03</span><h2>Application evidence</h2></div></div>
        <div className="organisation-evaluation-declarations">
          <strong>Bidder declarations</strong>
          {declarationItems.length ? declarationItems.map(([label, value]) => (
            <div key={label}><span>{label.replaceAll('_', ' ')}</span><strong>{declarationLabel(value)}</strong></div>
          )) : <p>No declarations were saved with this application.</p>}
          <div><span>Terms accepted</span><strong>{bid.application_data?.terms_accepted ? 'Yes' : 'Not recorded'}</strong></div>
        </div>
        <div className="organisation-evaluation-required-documents">
          <h3>Tender-required documents <span>{requiredDocuments.filter((document) => document.status === 'submitted').length} of {requiredDocuments.length} submitted</span></h3>
          {requiredDocuments.length ? requiredDocuments.map((document) => (
            <div key={document.category}><span>{document.category}</span><StatusPill value={document.status} labels={{ submitted: 'Submitted', not_submitted: 'Missing' }} /></div>
          )) : <p>No specific documents were marked as required for this tender.</p>}
        </div>
        <div className="organisation-evaluation-document-list">
          <h3>Submitted application documents <span>{documentItems.length} files</span></h3>
          {documentItems.length ? documentItems.map((document) => (
            <DocumentLink key={document.id} title={document.category || document.title} name={document.title} previewUrl={document.preview_url} downloadUrl={document.download_url} metadata={dateLabel(document.uploaded_at)} />
          )) : <p className="organisation-evaluation-empty">No technical documents attached.</p>}
        </div>
      </section>

      <section className="organisation-evaluation-section">
        <div className="organisation-evaluation-section-title"><div><span>04</span><h2>Published tender requirements</h2></div><p>Criteria are shown as published; this page does not rate or qualify bidders.</p></div>
        {requirementGroups.length ? requirementGroups.map(([title, items]) => (
          <div className="organisation-evaluation-requirement-group" key={title}>
            <h3>{title}<span>{items.length}</span></h3>
            {items.map((item) => (
              <article className="organisation-evaluation-requirement" key={item.key}>
                <div className="organisation-evaluation-requirement-copy"><strong>{item.label}</strong><p>{item.description || 'No additional tender description.'}</p></div>
              </article>
            ))}
          </div>
        )) : <p className="organisation-evaluation-empty">No additional eligibility, experience or technical requirements were specified.</p>}
      </section>

      <section className="organisation-evaluation-section">
        <div className="organisation-evaluation-section-title"><div><span>05</span><h2>Clarifications & history</h2></div></div>
        {(detail.clarifications || []).map((item) => (
          <article className="organisation-evaluation-clarification" key={item.id}>
            <div className="organisation-evaluation-clarification-heading">
              <div><strong>{item.submitted_by_name}</strong><small>{dateLabel(item.created_at)} · Due {dateLabel(item.deadline)}</small></div>
              <StatusPill value={item.status} />
            </div>
            <p><b>Question</b>{item.query}</p>
            {item.attachment_preview_url && <DocumentLink title="Clarification attachment" previewUrl={item.attachment_preview_url} downloadUrl={item.attachment_download_url} />}
            {item.response && <p><b>Response</b>{item.response}</p>}
            {item.response_attachment_preview_url && <DocumentLink title="Response attachment" previewUrl={item.response_attachment_preview_url} downloadUrl={item.response_attachment_download_url} />}
            {item.history?.length > 0 && (
              <details className="organisation-evaluation-history">
                <summary>History · {item.history.length} events</summary>
                {item.history.map((event) => <div key={event.id}><strong>{event.event_type.replaceAll('_', ' ')}</strong><span>{event.changed_by_name} · {dateLabel(event.created_at)}</span>{event.remarks && <p>{event.remarks}</p>}</div>)}
              </details>
            )}
          </article>
        ))}
        {!detail.clarifications?.length && <p className="organisation-evaluation-empty">No clarification messages yet.</p>}
      </section>
    </aside>
  );
}

export function TechnicalEvaluationPage() {
  const [tenders, setTenders] = useState([]);
  const [tenderId, setTenderId] = useState('');
  const [workspace, setWorkspace] = useState(null);
  const [selectedBid, setSelectedBid] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loadingTenders, setLoadingTenders] = useState(true);
  const [loadingWorkspace, setLoadingWorkspace] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [tenderLoadFailed, setTenderLoadFailed] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    organisationGet('/organisation/tenders/')
      .then((rows) => {
        setTenders(rows);
        setTenderLoadFailed(false);
        const preferred = rows.find((tender) => ['active', 'closed'].includes(tender.status)) || rows[0];
        if (preferred) setTenderId(String(preferred.id));
      })
      .catch((requestError) => {
        setTenderLoadFailed(true);
        setError(errorText(requestError, 'Could not load Organisation tenders.'));
      })
      .finally(() => setLoadingTenders(false));
  }, []);

  useEffect(() => {
    if (!tenderId) return;
    setLoadingWorkspace(true);
    setWorkspace(null);
    setError('');
    const params = new URLSearchParams({ page: String(page), page_size: '20' });
    if (search.trim()) params.set('search', search.trim());
    organisationGet(`/organisation/tenders/${tenderId}/technical-evaluation/?${params}`)
      .then(setWorkspace)
      .catch((requestError) => setError(errorText(requestError, 'Could not load this tender’s technical evaluation.')))
      .finally(() => setLoadingWorkspace(false));
  }, [tenderId, search, page, refreshKey]);

  const loadDetail = useCallback(async (bidId) => {
    setLoadingDetail(true);
    setError('');
    try {
      const response = await organisationGet(`/organisation/bids/${bidId}/technical-evaluation/`);
      setDetail(response);
      setSelectedBid(bidId);
    } catch (requestError) {
      setError(errorText(requestError, 'Could not load the selected bid.'));
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  const tender = workspace?.tender;
  const results = workspace?.results || [];
  const pagination = workspace?.pagination;

  return (
    <div className="organisation-page organisation-evaluation-page">
      <PageHeading eyebrow="Bid management / application evidence" title="Technical Evaluation" description="View bidder profiles, submitted evidence and Admin-managed verification. This page does not score or qualify bidders.">
        <TenderPicker tenders={tenders} selected={tenderId} onChange={(value) => { setTenderId(value); setPage(1); setSelectedBid(null); setDetail(null); }} loading={loadingTenders} />
      </PageHeading>
      <Message kind="error" onDismiss={() => setError('')}>{error}</Message>
      {tender && (
        <>
          <div className="organisation-evaluation-tender-banner">
            <div><span>{tender.reference}</span><h2>{tender.title}</h2><small>Application deadline · {dateLabel(tender.submission_deadline)} · Technical opening · {dateLabel(tender.technical_bid_opening)}</small></div>
            <StatusPill value={tender.status} />
          </div>
          <div className="organisation-evaluation-metrics">
            <MetricCard label="Applications" value={workspace?.summary.total_applications} detail="For selected tender" icon={FiFileText} />
            <MetricCard label="Admin verified" value={workspace?.summary.admin_verified_profiles} detail="Company profiles" icon={FiCheckCircle} />
            <MetricCard label="Pending Admin review" value={workspace?.summary.admin_review_pending} detail="Company profiles" icon={FiClock} />
            <MetricCard label="Not yet verified" value={Math.max((workspace?.summary.total_applications || 0) - (workspace?.summary.admin_verified_profiles || 0), 0)} detail="Includes incomplete or rejected" icon={FiAlertCircle} />
          </div>
          <div className={`organisation-evaluation-workspace${selectedBid ? ' has-selection' : ''}`}>
            <section className="organisation-evaluation-queue">
              <div className="organisation-evaluation-queue-heading">
                <div><h2>Applications</h2><span>{pagination?.total || 0} bidders</span></div>
                <button type="button" className="organisation-evaluation-refresh" onClick={() => setRefreshKey((value) => value + 1)} aria-label="Refresh applications"><FiRefreshCw /></button>
              </div>
              <div className="organisation-evaluation-filters">
                <label><FiSearch /><input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Search bidder or reference" /></label>
              </div>
              <div className="organisation-evaluation-bid-list">
                {loadingWorkspace && <p className="organisation-evaluation-empty">Loading applications…</p>}
                {!loadingWorkspace && results.map((bid) => (
                  <button type="button" key={bid.id} onClick={() => loadDetail(bid.id)} className={`organisation-evaluation-bid-row${selectedBid === bid.id ? ' is-active' : ''}`}>
                    <BidderHeading bid={bid} />
                    <div className="organisation-evaluation-bid-row-meta"><span>{bid.bid_reference}</span><StatusPill value={bid.company_verification_status || 'not_submitted'} labels={COMPANY_VERIFICATION_LABELS} /></div>
                    <small>{(bid.required_documents_status || []).filter((document) => document.status === 'submitted').length} of {(bid.required_documents_status || []).length} required documents submitted · Applied {dateLabel(bid.submission_time)}</small>
                  </button>
                ))}
                {!loadingWorkspace && !results.length &&                 <p className="organisation-evaluation-empty">No applications match this tender and search.</p>}
              </div>
              {pagination?.pages > 1 && <div className="organisation-evaluation-pagination"><button type="button" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}><FiArrowLeft /> Previous</button><span>Page {page} of {pagination.pages}</span><button type="button" disabled={page >= pagination.pages} onClick={() => setPage((value) => value + 1)}>Next <FiArrowRight /></button></div>}
            </section>
            {selectedBid ? (
              <TechnicalBidDetail
                detail={detail}
                loading={loadingDetail}
                onClose={() => { setSelectedBid(null); setDetail(null); }}
              />
            ) : (
              <section className="organisation-evaluation-detail organisation-evaluation-detail--empty">
                <span><FiFileText /></span><h2>Select an application</h2><p>Open a bidder record to view the company profile, Admin verification, application answers and submitted documents.</p>
              </section>
            )}
          </div>
        </>
      )}
      {!loadingTenders && !tenderLoadFailed && !tenders.length && <div className="organisation-evaluation-empty-state"><FiFileText /><h2>No tenders to evaluate</h2><p>Tenders will appear here when they have received applications.</p></div>}
    </div>
  );
}

function FinancialDetail({ row, onSave, onDownload, downloading, saving, finalised }) {
  const [status, setStatus] = useState(row.evaluation_status);
  const [remarks, setRemarks] = useState(row.evaluation_remarks || '');
  const [message, setMessage] = useState('');

  useEffect(() => {
    setStatus(row.evaluation_status);
    setRemarks(row.evaluation_remarks || '');
    setMessage('');
  }, [row]);

  return (
    <div className="organisation-financial-detail">
      <div className="organisation-financial-detail-heading"><BidderHeading bid={row} /><span className="organisation-financial-decision-badge">{row.rank ? `Responsive rank L${row.rank}` : 'Rank not assigned'} · <StatusPill value={row.evaluation_status} /></span></div>
      <div className="organisation-financial-audit-line">
        <span><FiUnlock /> Opened {dateLabel(row.opened_at)}{row.opened_by_name ? ` by ${row.opened_by_name}` : ''}</span>
        {row.evaluated_at && <span>Last reviewed {dateLabel(row.evaluated_at)}{row.evaluated_by_name ? ` by ${row.evaluated_by_name}` : ''}</span>}
      </div>
      <div className="organisation-financial-amount-card"><span>Submitted quoted total</span><strong>{money(row.quoted_amount)}</strong><small>Calculated from this bidder’s locked submitted BOQ</small></div>
      <div className="organisation-table-wrap organisation-financial-table-wrap">
        <table className="organisation-table organisation-table--wide">
          <thead><tr><th>Line item</th><th>Qty / unit</th><th>Rate</th><th>Charges & taxes</th><th>Line total</th></tr></thead>
          <tbody>{(row.boq_data?.items || []).map((item, index) => (
            <tr key={`${row.bid_id}-${index}`}>
              <td><strong>{item.description || `Item ${index + 1}`}</strong>{item.specification && <small>{item.specification}</small>}</td>
              <td>{item.quantity || '—'} {item.unit || ''}</td>
              <td>{money(item.bidder_rate)}</td>
              <td>{Object.entries(item.charges || {}).filter(([, value]) => value !== '' && value !== null).map(([key, value]) => <span className="organisation-financial-charge" key={key}>{key.replaceAll('_', ' ')}: {value}</span>)}</td>
              <td>{money(item.amounts?.total)}</td>
            </tr>
          ))}</tbody>
          <tfoot><tr><th colSpan="4">Submitted total</th><th>{money(row.boq_data?.total || row.quoted_amount)}</th></tr></tfoot>
        </table>
      </div>
      {row.original_workbook_url && (
        <button type="button" className="organisation-secondary-action organisation-financial-download" onClick={() => onDownload(row)} disabled={downloading}><FiDownload />{downloading ? 'Preparing workbook…' : 'Download original submitted workbook'}</button>
      )}
      <section className="organisation-financial-decision">
        <h3>Manual financial review</h3>
        <p>Record the review decision. The submitted bid and its original BOQ remain unchanged.</p>
        <label><span>Decision</span><select value={status} onChange={(event) => setStatus(event.target.value)} disabled={finalised}>
          {FINANCIAL_DECISIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <label><span>Evaluation remarks {status === 'non_responsive' && <b>Required</b>}</span><textarea value={remarks} onChange={(event) => setRemarks(event.target.value)} rows="3" maxLength={4000} required={status === 'non_responsive'} disabled={finalised} placeholder="Record the financial review basis or discrepancy." /></label>
        {message && <Message kind="error">{message}</Message>}
        <button
          type="button"
          className="organisation-primary-action"
          disabled={saving || finalised || (status === 'non_responsive' && !remarks.trim())}
          onClick={async () => {
            try {
              await onSave(row.bid_id, { status, remarks });
            } catch (error) {
              setMessage(errorText(error, 'Could not save this financial decision.'));
            }
          }}
        >{saving ? 'Saving decision…' : 'Save financial decision'}</button>
      </section>
      {row.evaluation_history?.length > 0 && (
        <details className="organisation-evaluation-history">
          <summary>Decision history · {row.evaluation_history.length} entries</summary>
          {row.evaluation_history.map((event) => <div key={event.id}><strong><StatusPill value={event.status} /></strong><span>{event.changed_by_name} · {dateLabel(event.created_at)}</span>{event.remarks && <p>{event.remarks}</p>}</div>)}
        </details>
      )}
    </div>
  );
}

function ComparativeBOQ({ rows, onSelectBid, selectedBid }) {
  const items = rows[0]?.boq_data?.items || [];
  if (!rows.length) return null;
  function chargeLabel(field) {
    return field.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
  }
  return (
    <section className="organisation-financial-comparative">
      <div className="organisation-evaluation-queue-heading">
        <div><h2>Comparative BOQ</h2><span>Compare submitted rate, each charge/tax and calculated line total · select a bidder to review</span></div>
      </div>
      <div className="organisation-table-wrap">
        <table className="organisation-table organisation-table--wide">
          <thead>
            <tr>
              <th scope="col">Published BOQ item</th>
              {rows.map((row) => (
                <th scope="col" key={row.bid_id}>
                  <button type="button" className={`organisation-financial-comparison-bidder${selectedBid === row.bid_id ? ' is-active' : ''}`} onClick={() => onSelectBid(row.bid_id)}>
                    <span>{row.rank ? `L${row.rank} · ` : ''}{row.bidder_company_name || row.bidder_name}</span>
                    <small>{row.bid_reference}</small>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>{items.map((item, index) => (
            <tr key={`${item.description || 'item'}-${index}`}>
              <th scope="row"><strong>{item.description || `Item ${index + 1}`}</strong><small>{item.quantity || '—'} {item.unit || ''}</small></th>
              {rows.map((row) => {
                const submittedItem = row.boq_data?.items?.[index];
                if (!submittedItem) {
                  return <td key={row.bid_id} className={selectedBid === row.bid_id ? 'is-selected' : ''}>No matching submitted line</td>;
                }
                const charges = Object.entries(submittedItem.charges || {});
                const amounts = submittedItem.amounts || {};
                return (
                  <td key={row.bid_id} className={selectedBid === row.bid_id ? 'is-selected' : ''}>
                    <div className="organisation-financial-comparison-values">
                      <span>Rate <strong>{money(submittedItem.bidder_rate)}</strong></span>
                      {charges.length > 0 && (
                        <small>{charges.map(([field, value]) => `${chargeLabel(field)}: ${value || '0'}`).join(' · ')}</small>
                      )}
                      {Object.keys(amounts).filter((field) => field !== 'total').length > 0 && (
                        <small>{Object.entries(amounts).filter(([field]) => field !== 'total').map(([field, value]) => `${chargeLabel(field)}: ${money(value)}`).join(' · ')}</small>
                      )}
                      <strong>Line total {money(amounts.total)}</strong>
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}</tbody>
          <tfoot><tr><th scope="row">Submitted BOQ total</th>{rows.map((row) => <th key={row.bid_id} className={selectedBid === row.bid_id ? 'is-selected' : ''}>{money(row.quoted_amount)}</th>)}</tr></tfoot>
        </table>
      </div>
    </section>
  );
}

export function FinancialEvaluationPage() {
  const [tenders, setTenders] = useState([]);
  const [tenderId, setTenderId] = useState('');
  const [data, setData] = useState(null);
  const [selectedBid, setSelectedBid] = useState(null);
  const [loading, setLoading] = useState(true);
  const [tenderLoadFailed, setTenderLoadFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [reopenReason, setReopenReason] = useState('');
  const [downloadingBidId, setDownloadingBidId] = useState(null);
  const [filter, setFilter] = useState('all');
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    organisationGet('/organisation/tenders/')
      .then((rows) => {
        setTenders(rows);
        setTenderLoadFailed(false);
        const preferred = rows.find((tender) => ['closed', 'awarded'].includes(tender.status)) || rows[0];
        if (preferred) setTenderId(String(preferred.id));
      })
      .catch((requestError) => {
        setTenderLoadFailed(true);
        setError(errorText(requestError, 'Could not load tenders.'));
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!tenderId) return;
    setLoading(true);
    setData(null);
    setError('');
    organisationGet(`/organisation/tenders/${tenderId}/financial-evaluation/`)
      .then(setData)
      .catch((requestError) => setError(errorText(requestError, 'Could not load financial evaluation data.')))
      .finally(() => setLoading(false));
  }, [tenderId, refreshKey]);

  const rows = data?.comparative_statement || [];
  const bidders = data?.eligible_bidders || [];
  const summary = data?.summary || {};
  const opened = Boolean(data?.financial_opened);
  const selectedRow = rows.find((row) => row.bid_id === selectedBid);
  const filteredBidders = useMemo(() => bidders.filter((bid) => {
    if (filter === 'submitted') return bid.boq_status === 'submitted';
    if (filter === 'missing') return bid.boq_status === 'not_submitted';
    if (filter === 'opened') return bid.opening_status === 'opened';
    if (filter === 'sealed') return bid.opening_status === 'sealed';
    return true;
  }), [bidders, filter]);

  async function openFinancialBids() {
    setBusy(true);
    setError('');
    try {
      await organisationWrite('post', `/organisation/tenders/${tenderId}/financial-bids/open/`, {});
      setConfirmOpen(false);
      setRefreshKey((value) => value + 1);
    } catch (requestError) {
      setError(errorText(requestError, 'Could not open sealed financial BOQs.'));
    } finally {
      setBusy(false);
    }
  }

  async function saveDecision(bidId, payload) {
    setBusy(true);
    setError('');
    try {
      await organisationWrite('post', `/organisation/bids/${bidId}/financial-evaluation/`, payload);
      setRefreshKey((value) => value + 1);
    } catch (requestError) {
      throw requestError;
    } finally {
      setBusy(false);
    }
  }

  async function downloadSubmittedWorkbook(row) {
    setDownloadingBidId(row.bid_id);
    setError('');
    try {
      const file = await organisationDownload(`/organisation/bids/${row.bid_id}/financial-boq/workbook/`);
      const objectUrl = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = objectUrl;
      link.download = `${row.bid_reference}-submitted-BOQ.xlsx`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (requestError) {
      setError(errorText(requestError, 'Could not download the submitted BOQ workbook.'));
    } finally {
      setDownloadingBidId(null);
    }
  }

  async function finalise(action, reason = '') {
    setBusy(true);
    setError('');
    try {
      await organisationWrite('post', `/organisation/tenders/${tenderId}/financial-evaluation/finalise/`, { action, reason });
      setConfirmOpen(false);
      setReopenReason('');
      setRefreshKey((value) => value + 1);
    } catch (requestError) {
      setError(errorText(requestError, 'Could not update financial evaluation status.'));
    } finally {
      setBusy(false);
    }
  }

  const selectedTender = data?.tender || tenders.find((item) => String(item.id) === tenderId);

  return (
    <div className="organisation-page organisation-evaluation-page">
      <PageHeading eyebrow="Bid management / financial stage" title="Financial Evaluation" description="Open sealed BOQs only when authorised, compare submitted prices and record a reasoned financial decision.">
        <TenderPicker tenders={tenders} selected={tenderId} onChange={(value) => { setTenderId(value); setSelectedBid(null); }} loading={!tenders.length && loading} />
      </PageHeading>
      <Message kind="error" onDismiss={() => setError('')}>{error}</Message>
      {selectedTender && (
        <>
          <div className="organisation-evaluation-tender-banner">
            <div><span>{selectedTender.reference || selectedTender.tender_reference}</span><h2>{selectedTender.title || selectedTender.tender_title}</h2><small>Financial opening · {dateLabel(selectedTender.financial_opening)}</small></div>
            <div className="organisation-financial-opening-state">
              {opened ? <StatusPill value="opened" labels={{ opened: 'Financial BOQs opened' }} /> : <StatusPill value="sealed" labels={{ sealed: 'Prices confidential' }} />}
              {data?.opening_allowed && summary.bids_awaiting_opening > 0 && (
                <button type="button" className="organisation-primary-action" onClick={() => setConfirmOpen(true)} disabled={busy}><FiUnlock /> Open submitted BOQs</button>
              )}
            </div>
          </div>
          <div className="organisation-evaluation-metrics">
            <MetricCard label="Eligible applications" value={summary.eligible_applications} detail="Available for financial review" icon={FiFileText} />
            <MetricCard label="BOQs received" value={summary.boqs_submitted} detail={`${summary.boqs_missing || 0} missing`} icon={FiFileText} />
            <MetricCard label={opened ? 'Awaiting decision' : 'Sealed BOQs'} value={opened ? summary.under_evaluation : summary.bids_awaiting_opening} detail={opened ? 'Require manual review' : 'Confidential until opened'} icon={FiLock} />
            <MetricCard label="Responsive" value={summary.financially_responsive} detail={`${summary.financially_non_responsive || 0} non-responsive`} icon={FiCheckCircle} />
          </div>

          {confirmOpen === true && (
            <div className="organisation-evaluation-confirm" role="dialog" aria-modal="true" aria-labelledby="open-financial-title">
              <div className="organisation-evaluation-confirm-card">
                <span className="organisation-evaluation-confirm-icon"><FiUnlock /></span>
                <h2 id="open-financial-title">Open submitted financial BOQs?</h2>
                <p>This action reveals submitted prices to authorised Organisation users and is recorded in the audit history. It cannot be undone.</p>
                <div className="organisation-evaluation-confirm-actions"><button type="button" className="organisation-secondary-action" onClick={() => setConfirmOpen(false)} disabled={busy}>Cancel</button><button type="button" className="organisation-primary-action" onClick={openFinancialBids} disabled={busy}>{busy ? 'Opening…' : 'Confirm and open'}</button></div>
              </div>
            </div>
          )}

          {summary.evaluation_finalised && (
            <div className="organisation-evaluation-finalised-banner"><FiCheckCircle /><div><strong>Financial evaluation finalised</strong><span>{dateLabel(selectedTender.evaluation_finalised_at)}{selectedTender.evaluation_finalised_by ? ` · ${selectedTender.evaluation_finalised_by}` : ''}</span></div></div>
          )}

          {opened ? (
            <>
            <ComparativeBOQ rows={rows} onSelectBid={setSelectedBid} selectedBid={selectedBid} />
            <div className={`organisation-financial-workspace${selectedBid ? ' has-selection' : ''}`}>
              <section className="organisation-evaluation-queue">
                <div className="organisation-evaluation-queue-heading"><div><h2>Applications</h2><span>{filteredBidders.length} shown · {bidders.length} total</span></div><button type="button" className="organisation-evaluation-refresh" aria-label="Refresh financial bids" onClick={() => setRefreshKey((value) => value + 1)}><FiRefreshCw /></button></div>
                <div className="organisation-evaluation-filters">
                  <select value={filter} onChange={(event) => setFilter(event.target.value)} aria-label="Filter bidders">
                    <option value="all">All bidders</option><option value="submitted">BOQ submitted</option><option value="missing">BOQ missing</option><option value="opened">Opened</option><option value="sealed">Sealed</option>
                  </select>
                </div>
                <div className="organisation-evaluation-bid-list">
                  {loading && <p className="organisation-evaluation-empty">Loading financial bids…</p>}
                  {!loading && filteredBidders.map((bid) => {
                    const row = rows.find((candidate) => candidate.bid_id === bid.bid_id);
                    return (
                      <button type="button" key={bid.bid_id} className={`organisation-evaluation-bid-row${selectedBid === bid.bid_id ? ' is-active' : ''}`} onClick={() => row && setSelectedBid(bid.bid_id)} disabled={!row}>
                        <BidderHeading bid={bid} />
                        <div className="organisation-evaluation-bid-row-meta"><span>{bid.bid_reference}</span><StatusPill value={row?.evaluation_status || bid.opening_status} labels={{ not_submitted: 'BOQ missing', sealed: 'Sealed', opened: 'Opened', pending: 'Pending review' }} /></div>
                        <small>{row ? money(row.quoted_amount) : 'BOQ not submitted'}</small>
                      </button>
                    );
                  })}
                  {!loading && !filteredBidders.length && <p className="organisation-evaluation-empty">No bidders match this filter.</p>}
                </div>
                {!summary.evaluation_finalised ? (
                  <div className="organisation-financial-finalise">
                    {summary.under_evaluation > 0 || summary.boqs_missing > 0 || summary.bids_awaiting_opening > 0 ? <p>Open any sealed BOQs, resolve missing submissions and finish every review before finalising.</p> : (
                      <button type="button" className="organisation-primary-action" onClick={() => setConfirmOpen('finalise')} disabled={busy || !bidders.length}>Finalise financial evaluation</button>
                    )}
                  </div>
                ) : (
                  <div className="organisation-financial-reopen">
                    <label><span>Reason to reopen review</span><textarea value={reopenReason} onChange={(event) => setReopenReason(event.target.value)} rows="2" placeholder="Required for audit history" /></label>
                    <button type="button" className="organisation-secondary-action" disabled={busy || !reopenReason.trim()} onClick={() => finalise('reopen', reopenReason)}>Reopen evaluation</button>
                  </div>
                )}
              </section>
              <section className="organisation-evaluation-detail">
                {selectedRow ? <FinancialDetail key={selectedRow.bid_id} row={selectedRow} onSave={saveDecision} onDownload={downloadSubmittedWorkbook} downloading={downloadingBidId === selectedRow.bid_id} saving={busy} finalised={summary.evaluation_finalised} /> : <div className="organisation-evaluation-detail--empty"><span><FiLock /></span><h2>Select an opened BOQ</h2><p>Financial values are shown only after the authorised opening action.</p></div>}
              </section>
            </div>
            </>
          ) : (
            <section className="organisation-financial-sealed-panel">
              <span><FiLock /></span><h2>Submitted prices remain confidential</h2>
              <p>{summary.boqs_submitted ? `${summary.boqs_submitted} submitted BOQ(s) are sealed.` : 'No eligible application has submitted a financial BOQ yet.'} {data?.opening_allowed ? 'Use the opening action above to reveal received BOQs.' : 'The configured opening time has not arrived.'}</p>
              <div className="organisation-financial-sealed-list">{bidders.map((bid) => <div key={bid.bid_id}><BidderHeading bid={bid} /><span>{bid.boq_status === 'submitted' ? 'Submitted · amount sealed' : 'No financial BOQ submitted'}</span><StatusPill value={bid.boq_status} labels={{ submitted: 'Sealed', not_submitted: 'Missing' }} /></div>)}</div>
            </section>
          )}

          {confirmOpen === 'finalise' && (
            <div className="organisation-evaluation-confirm" role="dialog" aria-modal="true" aria-labelledby="finalise-financial-title">
              <div className="organisation-evaluation-confirm-card">
                <span className="organisation-evaluation-confirm-icon"><FiCheckCircle /></span>
                <h2 id="finalise-financial-title">Finalise financial evaluation?</h2>
                <p>Confirm that all eligible applications are considered and every opened BOQ has a recorded final decision. You can reopen this review later with an audit reason.</p>
                <div className="organisation-evaluation-confirm-actions"><button type="button" className="organisation-secondary-action" onClick={() => setConfirmOpen(false)} disabled={busy}>Continue reviewing</button><button type="button" className="organisation-primary-action" onClick={() => finalise('finalise')} disabled={busy}>{busy ? 'Finalising…' : 'Finalise evaluation'}</button></div>
              </div>
            </div>
          )}
        </>
      )}
      {!loading && !tenderLoadFailed && !tenders.length && <div className="organisation-evaluation-empty-state"><FiFileText /><h2>No tenders available</h2><p>Financial evaluation records will appear here for your tenders.</p></div>}
    </div>
  );
}
