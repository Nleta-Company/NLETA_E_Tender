import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  FiAlertCircle,
  FiCheckCircle,
  FiClock,
  FiDownload,
  FiEye,
  FiFileText,
  FiSearch,
  FiStar,
  FiUpload,
  FiX,
} from 'react-icons/fi';
import InvestorProfileAvatar from '../components/InvestorProfileAvatar';
import InvestorTenderCard from '../components/InvestorTenderCard';
import BOQSheet from '../../shared/components/BOQSheet';
import UploadedBOQModal from '../../shared/components/UploadedBOQModal';
import {
  buildAttachmentFilename,
  findBoqAttachment,
  triggerBlobDownload,
} from '../../shared/utils/tenderDocuments';
import { apiFileUrl } from '../../config/env';
import {
  investorDelete,
  investorDownload,
  investorGet,
  investorPatch,
  investorPost,
  investorUpload,
} from '../services/investorApi';
import { createBoqDraft, updateBoqDraftItem } from '../../shared/utils/boqDraft';

function PageHeader({ title, description, action }) {
  return (
    <div className="investor-page-heading">
      <div>
        <nav className="investor-breadcrumb" aria-label="Breadcrumb"><span>Investor Workspace</span><b>/</b><strong>{title}</strong></nav>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}

function getApiErrorMessage(error, fallback) {
  const data = error.response?.data;
  if (typeof data?.detail === 'string') return data.detail;
  const messages = [];
  function collect(value, label) {
    if (typeof value === 'string') {
      messages.push(label ? `${label}: ${value}` : value);
    } else if (Array.isArray(value)) {
      value.forEach((item) => collect(item, label));
    } else if (value && typeof value === 'object') {
      Object.entries(value).forEach(([key, item]) => collect(item, label ? `${label}.${key}` : key));
    }
  }
  collect(data, '');
  return messages.join(' · ') || fallback;
}

function roundMoney(value) {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

function formatRegistrationDeadline(value) {
  if (!value) return 'Not set';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Not available'
    : date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

export function InvestorApplicationBOQPage() {
  const { bidId } = useParams();
  const location = useLocation();
  const [record, setRecord] = useState(null);
  const [draft, setDraft] = useState(null);
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [downloadingWorkbook, setDownloadingWorkbook] = useState(false);
  const loaded = useRef(false);
  const skipFirstSave = useRef(true);
  const saveQueue = useRef(Promise.resolve());
  const endpoint = `/investor/financial-bids/${bidId}/`;
  const returnTo = location.state?.returnTo || '/investor/applications';

  useEffect(() => {
    let active = true;
    loaded.current = false;
    skipFirstSave.current = true;
    setLoading(true);
    investorGet(endpoint)
      .then((data) => {
        if (!active) return;
        const fields = data.boq?.pricing_fields || [];
        const savedRows = data.draft?.items || [];
        setDraft({
          items: (data.boq?.items || []).map((_, index) => ({
            bidder_rate: savedRows[index]?.bidder_rate || '',
            charges: Object.fromEntries(fields.map((field) => [
              field,
              savedRows[index]?.charges?.[field] || '',
            ])),
            ...(fields.includes('adjustment_amount')
              ? { adjustment_type: savedRows[index]?.adjustment_type || 'addition' }
              : {}),
          })),
          remarks: data.draft?.remarks || '',
        });
        setRecord(data);
        loaded.current = true;
      })
      .catch((error) => {
        if (active) setMessage(getApiErrorMessage(error, 'Could not load the tender BOQ.'));
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [endpoint]);

  useEffect(() => {
    if (!loaded.current || !record?.boq || record.financial_bid || !draft || finalizing) return undefined;
    if (skipFirstSave.current) {
      skipFirstSave.current = false;
      return undefined;
    }
    const timer = window.setTimeout(() => {
      setSaving(true);
      const request = saveQueue.current
        .catch(() => undefined)
        .then(() => investorPatch(endpoint, draft));
      saveQueue.current = request;
      request
        .then(() => setMessage('Draft saved automatically.'))
        .catch((error) => setMessage(getApiErrorMessage(error, 'Could not save your BOQ draft.')))
        .finally(() => setSaving(false));
    }, 500);
    return () => window.clearTimeout(timer);
  }, [draft, endpoint, finalizing, record]);

  function updateRow(index, update) {
    setMessage('');
    setDraft((current) => ({
      ...current,
      items: current.items.map((row, rowIndex) => rowIndex === index
        ? { ...row, ...update }
        : row),
    }));
  }

  function previewTotal() {
    if (!record?.boq || !draft) return 0;
    const total = record.boq.items.reduce((sum, item, index) => {
      const row = draft.items[index] || {};
      const rate = Number(row.bidder_rate) || 0;
      const base = roundMoney(
        item.quantity === null || item.quantity === undefined || item.quantity === ''
          ? rate
          : Number(item.quantity) * rate,
      );
      const charges = row.charges || {};
      const duty = roundMoney(base * (Number(charges.custom_duty_percent) || 0) / 100);
      const excise = Number(charges.excise_duty_amount) || 0;
      const vat = Number(charges.vat_amount) || 0;
      const freight = Number(charges.freight_amount) || 0;
      const other = Number(charges.other_charges_amount) || 0;
      const adjustmentValue = Number(charges.adjustment_amount) || 0;
      const adjustment = row.adjustment_type === 'deduction' ? -adjustmentValue : adjustmentValue;
      const taxable = roundMoney(Math.max(0, base + duty + excise + vat + freight + other + adjustment));
      const gst = roundMoney(taxable * (Number(charges.gst_percent) || 0) / 100);
      return sum + taxable + gst;
    }, 0);
    return roundMoney(total);
  }

  async function submitFinal() {
    setSaving(true);
    setFinalizing(true);
    setMessage('');
    try {
      await saveQueue.current.catch(() => undefined);
      await investorPatch(endpoint, draft);
      const response = await investorPost(endpoint, {});
      setRecord((current) => ({ ...current, ...response, boq: null, draft: null }));
      setMessage('Your BOQ has been submitted and locked.');
      setConfirming(false);
    } catch (error) {
      setMessage(getApiErrorMessage(error, 'Could not submit the BOQ.'));
    } finally {
      setSaving(false);
      setFinalizing(false);
    }
  }

  async function downloadSubmittedWorkbook() {
    setDownloadingWorkbook(true);
    setMessage('');
    try {
      const file = await investorDownload(`/investor/financial-bids/${bidId}/workbook/`);
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = financial.original_workbook_name || `submitted-BOQ-${bidId}.xlsx`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setMessage(getApiErrorMessage(error, 'Could not download the submitted BOQ workbook.'));
    } finally {
      setDownloadingWorkbook(false);
    }
  }
  const pricingLabels = {
    custom_duty_percent: 'Custom duty (%)',
    excise_duty_amount: 'Excise duty (INR)',
    vat_amount: 'VAT (INR)',
    freight_amount: 'Freight / transport (INR)',
    other_charges_amount: 'Other charges (INR)',
    adjustment_amount: 'Addition / deduction (INR)',
    gst_percent: 'GST (%)',
  };
  const financial = record?.financial_bid;

  return (
    <div className="investor-page">
      <PageHeader
        title="Tender BOQ"
        description="Complete, save, download, and submit your confidential item-wise quotation."
        action={<Link className="investor-secondary-action" to={returnTo}>{returnTo.startsWith('/investor/tenders/') ? 'Back to Tender' : 'Back to My Applications'}</Link>}
      />
      {message && <div className="investor-state" role="status">{message}</div>}
      {loading ? <div className="investor-state">Loading the published BOQ…</div> : null}
      {!loading && financial ? (
        <Panel title="Submitted BOQ">
          <div className="investor-detail-grid">
            {financial.boq_data?.items?.length > 0 && (
              <div><span>Total quoted amount</span><strong>₹{Number(financial.quoted_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</strong></div>
            )}
            {financial.original_workbook_name && (
              <div><span>Submitted BOQ file</span><strong>{financial.original_workbook_name}</strong></div>
            )}
            <div><span>Opening status</span><strong>{financial.opened ? 'Opened' : 'Confidential / Not opened'}</strong></div>
          </div>
          {financial.original_workbook_url && (
            <button
              type="button"
              className="investor-secondary-action"
              onClick={downloadSubmittedWorkbook}
              disabled={downloadingWorkbook}
            >
              <FiDownload aria-hidden="true" />
              {downloadingWorkbook ? 'Preparing…' : `Download submitted BOQ${financial.original_workbook_name ? ` · ${financial.original_workbook_name}` : ''}`}
            </button>
          )}
          {financial.boq_data?.items?.length > 0 && (
            <div className="investor-table-wrap investor-financial-boq-wrap">
              <table className="investor-table investor-table--wide">
                <thead><tr><th>Item</th><th>Qty / unit</th><th>Bidder rate</th><th>Charges and tax</th><th>Computed line total</th></tr></thead>
                <tbody>{financial.boq_data.items.map((item, index) => (
                  <tr key={index}>
                    <td>{item.description}</td>
                    <td>{item.quantity} {item.unit}</td>
                    <td>₹{item.bidder_rate}</td>
                    <td>
                      {Object.entries(item.charges || {}).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`).join(' · ') || '—'}
                      <br />GST amount: ₹{item.amounts?.gst || '0.00'}
                      <br />Taxable base: ₹{item.amounts?.taxable_base || '0.00'}
                    </td>
                    <td>₹{item.amounts?.total || '—'}</td>
                  </tr>
                ))}</tbody>
                <tfoot><tr><th colSpan="4">Total quoted amount</th><th>₹{financial.boq_data?.total || financial.quoted_amount}</th></tr></tfoot>
              </table>
            </div>
          )}
        </Panel>
      ) : null}
      {!loading && !financial && record?.boq && draft && (
        <Panel title={`${record.boq.contract_number || 'Published BOQ'} · ${record.boq.items.length} items`}>
          <p className="investor-financial-boq-note">
            Enter your price details below. Your draft is private to your account and will remain editable until final submission. The organisation cannot view it before the authorised bid opening.
          </p>
          <p className="investor-financial-boq-note">
            GST is calculated on the bidder base plus configured duties, freight, other charges, and any signed adjustment. Final totals are validated and recalculated by the server.
          </p>
          <div className="investor-table-wrap investor-financial-boq-wrap">
            <table className="investor-table investor-table--wide investor-financial-boq-table">
              <thead><tr>
                <th>Section / description</th><th>Quantity</th><th>Bidder rate (₹ / unit)</th>
                {(record.boq.pricing_fields || []).map((field) => <th key={field}>{pricingLabels[field] || field}</th>)}
                <th>Calculated total (₹)</th>
              </tr></thead>
              <tbody>{record.boq.items.map((item, index) => {
                const row = draft.items[index] || { bidder_rate: '', charges: {} };
                const charges = row.charges || {};
                const rate = Number(row.bidder_rate) || 0;
                const base = roundMoney(
                  item.quantity === null || item.quantity === undefined || item.quantity === ''
                    ? rate
                    : Number(item.quantity) * rate,
                );
                const duty = roundMoney(base * (Number(charges.custom_duty_percent) || 0) / 100);
                const excise = Number(charges.excise_duty_amount) || 0;
                const vat = Number(charges.vat_amount) || 0;
                const freight = Number(charges.freight_amount) || 0;
                const other = Number(charges.other_charges_amount) || 0;
                const adjustmentValue = Number(charges.adjustment_amount) || 0;
                const adjustment = row.adjustment_type === 'deduction' ? -adjustmentValue : adjustmentValue;
                const taxable = roundMoney(Math.max(0, base + duty + excise + vat + freight + other + adjustment));
                const gst = roundMoney(taxable * (Number(charges.gst_percent) || 0) / 100);
                const lineTotal = taxable + gst;
                return (
                  <tr key={index}>
                    <td><strong>{item.section || item.item_code || `Item ${index + 1}`}</strong><br />{item.description}</td>
                    <td>{item.quantity === null || item.quantity === undefined || item.quantity === '' ? 'Lump sum' : `${item.quantity} ${item.unit || ''}`}</td>
                    <td><input aria-label={`Bidder rate for item ${index + 1}`} type="number" min="0" step="0.01" value={row.bidder_rate} disabled={finalizing} onChange={(event) => updateRow(index, { bidder_rate: event.target.value })} /></td>
                    {(record.boq.pricing_fields || []).map((field) => (
                      <td key={field}>
                        {field === 'adjustment_amount' && (
                          <select
                            aria-label={`Adjustment type for item ${index + 1}`}
                            value={row.adjustment_type || 'addition'}
                            disabled={finalizing}
                            onChange={(event) => updateRow(index, { adjustment_type: event.target.value })}
                          >
                            <option value="addition">Add</option><option value="deduction">Deduct</option>
                          </select>
                        )}
                        <input
                          aria-label={`${pricingLabels[field] || field} for item ${index + 1}`}
                          type="number"
                          min="0"
                          max={field.endsWith('_percent') ? '100' : undefined}
                          step="0.01"
                          value={charges[field] || ''}
                          disabled={finalizing}
                          onChange={(event) => updateRow(index, {
                            charges: { ...charges, [field]: event.target.value },
                          })}
                        />
                      </td>
                    ))}
                    <td>₹{lineTotal.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                  </tr>
                );
              })}</tbody>
              <tfoot><tr><th colSpan={Math.max(3, 3 + (record.boq.pricing_fields || []).length)}>Estimated total</th><th>₹{previewTotal().toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</th></tr></tfoot>
            </table>
          </div>
          <label className="investor-field investor-financial-boq-remarks"><span>Remarks (optional)</span><textarea rows="3" maxLength="2000" value={draft.remarks || ''} disabled={finalizing} onChange={(event) => setDraft((current) => ({ ...current, remarks: event.target.value }))} /></label>
          <div className="investor-financial-boq-footer">
            <span>{saving ? 'Saving draft…' : 'Draft autosaved'} · Total is recalculated by the server before submission.</span>
            {confirming ? (
              <div role="group" aria-label="Confirm BOQ submission">
                <span>Final submission cannot be changed. Submit this BOQ?</span>
                <button type="button" className="investor-primary-action" disabled={saving || finalizing} onClick={submitFinal}>Confirm final submission</button>
                <button type="button" className="investor-secondary-action" disabled={saving || finalizing} onClick={() => setConfirming(false)}>Review again</button>
              </div>
            ) : (
              <button type="button" className="investor-primary-action" disabled={saving || !draft.items.some((item) => item.bidder_rate)} onClick={() => setConfirming(true)}>Review and submit BOQ</button>
            )}
          </div>
        </Panel>
      )}
      {!loading && !financial && !record?.boq && <div className="investor-state">The organisation has not published a BOQ for this application yet.</div>}
    </div>
  );
}

export function InvestorClarificationsPage() {
  const [clarifications, setClarifications] = useState([]);
  const [applications, setApplications] = useState([]);
  const [selectedBid, setSelectedBid] = useState('');
  const [message, setMessage] = useState('');
  useEffect(() => {
    investorGet('/investor/clarifications/').then(setClarifications).catch(() => setClarifications([]));
    investorGet('/investor/applications/').then((rows) => { setApplications(rows); if (rows[0]) setSelectedBid(String(rows[0].id)); }).catch(() => setApplications([]));
  }, []);
  async function submit(event) {
    event.preventDefault();
    if (!selectedBid) {
      setMessage('Select a valid application before submitting a clarification.');
      return;
    }
    const form = new FormData(event.currentTarget);
    const query = String(form.get('query') || '').trim();
    if (!query) {
      setMessage('Enter a clarification question.');
      return;
    }
    await investorPost(`/investor/clarifications/${selectedBid}/`, { query })
      .then(() => {
        setMessage('Clarification submitted.');
        return investorGet('/investor/clarifications/');
      })
      .then(setClarifications)
      .catch((error) => setMessage(error.response?.data?.detail || 'Could not submit clarification.'));
  }
  async function respond(event, clarification) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const response = String(form.get('response') || '').trim();
    if (!response) {
      setMessage('Enter a response before submitting.');
      return;
    }
    await investorUpload(`/investor/clarifications/${clarification.id}/respond/`, form)
      .then(() => {
        setMessage('Your clarification response was sent.');
        return investorGet('/investor/clarifications/');
      })
      .then(setClarifications)
      .catch((error) => setMessage(error.response?.data?.detail || 'Could not send clarification response.'));
  }
  return (
    <div className="investor-page">
      <PageHeader title="Clarifications" description="Questions, responses and clarification history." />
      {message && <div className="investor-state">{message}</div>}
      <Panel title="Raise a Clarification">
        <form className="investor-form-grid" onSubmit={submit}>
          <label className="investor-field"><span>Application</span><select value={selectedBid} onChange={(event) => setSelectedBid(event.target.value)}>{applications.map((row) => <option value={row.id} key={row.id}>{row.bid_reference}</option>)}</select></label>
          <label className="investor-field investor-field--wide"><span>Question</span><textarea name="query" rows="5" required /></label>
          <button type="submit" className="investor-primary-action">Submit Question</button>
        </form>
      </Panel>
      <Panel title="Clarification History">
        {clarifications.map((item) => (
          <article className="investor-query" key={item.id}>
            <p><strong>{item.submitted_by_role === 'organisation' ? 'Organisation request:' : 'Your question:'}</strong> {item.query}</p>
            <p><strong>Status:</strong> {String(item.status || 'open').replaceAll('_', ' ')}</p>
            {item.deadline && <p><strong>Deadline:</strong> {new Date(item.deadline).toLocaleString('en-IN')}</p>}
            {item.attachment_download_url && <p><a href={apiFileUrl(item.attachment_download_url)}>Download request attachment</a></p>}
            {item.response && <p><strong>Response:</strong> {item.response}</p>}
            {item.response_attachment_download_url && <p><a href={apiFileUrl(item.response_attachment_download_url)}>Download response attachment</a></p>}
            {item.submitted_by_role === 'organisation' && ['open', 'further_review'].includes(item.status) && (
              <form className="investor-form-grid" onSubmit={(event) => respond(event, item)}>
                <label className="investor-field investor-field--wide"><span>Your response</span><textarea name="response" rows="3" required /></label>
                <label className="investor-field investor-field--wide"><span>Supporting document (optional)</span><input type="file" name="response_attachment" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx" /></label>
                <button type="submit" className="investor-primary-action">Send response</button>
              </form>
            )}
            {item.history?.length > 0 && (
              <details>
                <summary>History · {item.history.length} events</summary>
                {item.history.map((entry) => <p key={entry.id}><strong>{entry.event_type.replaceAll('_', ' ')}</strong> · {entry.changed_by_name} · {new Date(entry.created_at).toLocaleString('en-IN')}{entry.remarks ? ` — ${entry.remarks}` : ''}</p>)}
              </details>
            )}
          </article>
        ))}
        {!clarifications.length && <p>No clarification records.</p>}
      </Panel>
    </div>
  );
}

export function InvestorCorrigendumPage() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    investorGet('/investor/corrigenda/')
      .then(setRows)
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load corrigenda.'));
  }, []);
  return (
    <div className="investor-page">
      <PageHeader title="Corrigendum & Updates" description="Tender amendments and revised deadlines." />
      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      <Panel title="Corrigendum History">
        {rows.map((row) => <article className="investor-amendment-card" key={row.id}>
          <header><Link to={`/investor/tenders/${row.tender}`}>{row.tender_reference} — Amendment No. {row.amendment_number}</Link><span>{row.issue_date}</span></header>
          <strong>{row.reason}</strong><p>{row.details}</p>
          {row.revised_bid_submission_deadline && <small>Revised deadline: {row.revised_bid_submission_deadline.replace('T', ' ').slice(0, 16)}</small>}
          {row.revised_document_url && <a href={apiFileUrl(`${row.revised_document_url}?download=1`)} target="_blank" rel="noreferrer">{row.revised_document_title || 'Download revised document'}</a>}
        </article>)}
        {!rows.length && !error && <p>No corrigendum records.</p>}
      </Panel>
    </div>
  );
}

const BID_PROGRESS_STEPS = [
  { key: 'submitted', label: 'Application Submitted' },
  { key: 'technical', label: 'Technical Review' },
  { key: 'financial', label: 'Financial Review' },
  { key: 'result', label: 'Result' },
];

function InvestorBidProgress({ tracking }) {
  const stageIndex = tracking.stage === 'technical'
    ? 1
    : tracking.stage === 'financial'
      ? 2
      : tracking.stage === 'result_coming_soon' || tracking.stage === 'result'
        ? 3
        : 0;
  const progress = (stageIndex / (BID_PROGRESS_STEPS.length - 1)) * 100;

  return (
    <>
      <div
        className="investor-bid-progress"
        role="list"
        aria-label={`Application progress: ${tracking.label}`}
      >
        <div className="investor-bid-progress-track" aria-hidden="true">
          <span style={{ width: `${progress}%` }} />
        </div>
        {BID_PROGRESS_STEPS.map((step, index) => {
          const complete = index < stageIndex || (index === stageIndex && tracking.stage === 'result');
          const current = index === stageIndex && tracking.stage !== 'result';
          return (
            <div
              className={`investor-bid-progress-step${complete ? ' is-complete' : ''}${current ? ' is-current' : ''}`}
              key={step.key}
              role="listitem"
              aria-current={current ? 'step' : undefined}
            >
              <span className="investor-bid-progress-marker" aria-hidden="true">{complete ? '✓' : index + 1}</span>
              <span className="investor-bid-progress-label">{step.label}</span>
            </div>
          );
        })}
      </div>
      <div className={`investor-bid-status-banner investor-bid-status-banner--${tracking.stage}`}>
        <span>Current status</span>
        <strong>{tracking.label}</strong>
        <p>{tracking.message}</p>
      </div>
    </>
  );
}

function InvestorBidStatusCard({ application }) {
  const tracking = application.tracking || {
    stage: 'technical',
    label: 'Technical review',
    message: 'Your application has been received and is awaiting technical review.',
  };
  const uploadedBoq = findBoqAttachment(application.attachments || []);
  return (
    <article className="investor-bid-history-card">
      <header className="investor-bid-history-heading">
        <div>
          <span>{application.tender_reference} · Application {application.bid_reference}</span>
          <h2>{application.tender_title}</h2>
        </div>
        <span className="investor-registration-badge">{application.status?.replaceAll('_', ' ')}</span>
      </header>
      <p className="investor-bid-history-organisation">{application.organisation_name || 'Organisation not listed'}</p>
      <InvestorBidProgress tracking={tracking} />
      <footer>
        <span>Registration deadline {formatRegistrationDeadline(application.registration_deadline)}</span>
        <span>Submitted {application.submission_time?.replace('T', ' ').slice(0, 16) || '—'}</span>
        {application.tender_id && (
          <Link className="investor-secondary-action" to={`/investor/tenders/${application.tender_id}/document`} state={{ returnTo: '/investor/history' }}>Tender Document</Link>
        )}
        {uploadedBoq && application.tender_id && (
          <Link className="investor-secondary-action" to={`/investor/tenders/${application.tender_id}/document?doc=boq`} state={{ returnTo: '/investor/history' }}>Tender BOQ</Link>
        )}
        {application.has_boq && (
          <Link className="investor-secondary-action" to={`/investor/applications/${application.id}/boq`}>Open BOQ</Link>
        )}
      </footer>
    </article>
  );
}

export function InvestorBidHistoryPage() {
  const { bidId } = useParams();
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    investorGet('/investor/bid-history/')
      .then(setRows)
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load application status.'))
      .finally(() => setLoading(false));
  }, []);
  const applications = bidId ? rows.filter((row) => String(row.id) === bidId) : rows;
  return (
    <div className="investor-page">
      <PageHeader
        title={bidId ? 'Application Status' : 'Bid Status & History'}
        description={bidId ? 'Track this application through its review and published result.' : 'Track each tender application through review and published results.'}
        action={bidId && <Link className="investor-secondary-action" to="/investor/history">All Applications</Link>}
      />
      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      {loading ? <div className="investor-state">Loading your application status…</div> : null}
      {!loading && !error && (
        <Panel title={bidId ? 'Tender Progress' : `Tender Progress (${applications.length})`}>
          {applications.length ? (
            <div className="investor-bid-history-list">
              {applications.map((application) => (
                <InvestorBidStatusCard key={application.id} application={application} />
              ))}
            </div>
          ) : (
            <div className="investor-empty">
              {bidId ? 'No application was found for this tender.' : 'No submitted applications yet.'}
            </div>
          )}
        </Panel>
      )}
    </div>
  );
}

export function InvestorAwardsPage() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    investorGet('/investor/awards/')
      .then(setRows)
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load awards.'))
      .finally(() => setLoading(false));
  }, []);
  return (
    <div className="investor-page">
      <PageHeader title="Awarded Tenders" description="Award decisions published by Organisations for your submitted applications." />
      {error && <div className="investor-alert investor-alert--error" role="alert">{error}</div>}
      <Panel title="Awards">
        {rows.map((row) => (
          <article className="investor-award-card" key={row.id}>
            <div className="investor-award-card-heading">
              <div><span>{row.tender_reference}</span><h3>{row.tender_title}</h3></div>
              <strong className="investor-award-status">{String(row.award_status || '').replaceAll('_', ' ')}</strong>
            </div>
            <dl className="investor-award-details">
              <div><dt>Organisation</dt><dd>{row.organisation_name || '—'}</dd></div>
              <div><dt>Your bid</dt><dd>{row.bid_reference || '—'}</dd></div>
              <div><dt>Award amount</dt><dd>{row.award_amount ? `₹${Number(row.award_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}</dd></div>
              <div><dt>Award date</dt><dd>{row.award_date || '—'}</dd></div>
            </dl>
            {row.remarks && <p className="investor-award-remarks"><strong>Organisation remarks:</strong> {row.remarks}</p>}
            {(row.letter_of_award || row.work_order) && (
              <div className="investor-award-documents">
                {row.letter_of_award && <a href={apiFileUrl(row.letter_of_award.url)}>{row.letter_of_award.name || 'Download Letter of Award'}</a>}
                {row.work_order && <a href={apiFileUrl(row.work_order.url)}>{row.work_order.name || 'Download work order'}</a>}
              </div>
            )}
          </article>
        ))}
        {!rows.length && !loading && !error && <p className="investor-empty">No award decisions have been published for your bids yet.</p>}
        {loading && <p className="investor-empty">Loading award records…</p>}
      </Panel>
    </div>
  );
}

export function InvestorContractsPage() {
  const [rows, setRows] = useState([]);
  useEffect(() => { investorGet('/investor/contracts/').then(setRows).catch(() => setRows([])); }, []);
  return (
    <div className="investor-page">
      <PageHeader title="Contracts & Work Orders" description="Awarded contract details and completion status." />
      <Panel title="Contracts">
        <div className="investor-table-wrap"><table className="investor-table investor-table--wide"><thead><tr><th>Contract</th><th>Tender</th><th>Start</th><th>End</th><th>Status</th></tr></thead><tbody>{rows.map((row) => <tr key={row.contract_number}><td>{row.contract_number}</td><td>{row.tender_reference}</td><td>{row.start_date}</td><td>{row.end_date}</td><td><span className="investor-status">{row.completion_status}</span></td></tr>)}</tbody></table>{!rows.length && <div className="investor-empty">No contract records.</div>}</div>
      </Panel>
    </div>
  );
}

function formatInvestorDocumentSize(size) {
  if (!Number.isFinite(size)) return '';
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function investorDocumentMimeType(document) {
  if (document?.file_type) return document.file_type;
  const filename = document?.file_name || '';
  if (/\.pdf$/i.test(filename)) return 'application/pdf';
  if (/\.jpe?g$/i.test(filename)) return 'image/jpeg';
  if (/\.png$/i.test(filename)) return 'image/png';
  return '';
}

function InvestorDocumentCard({ requirement, document, feedback, busy, statusLabel, onPreview, onDownload }) {
  const status = document?.status || requirement.status || 'not_uploaded';
  const hasFile = Boolean(document?.file_name && document?.id);
  const fileType = investorDocumentMimeType(document);
  const fileTypeLabel = fileType.startsWith('image/')
    ? 'IMAGE'
    : fileType === 'application/pdf'
      ? 'PDF'
      : 'DOCUMENT';

  return (
    <article className="investor-profile-document-card" data-document-type={requirement.document_type}>
      <div className="investor-document-thumbnail" aria-hidden="true">
        <FiFileText />
        <span>{hasFile ? fileTypeLabel : 'REQUIRED DOCUMENT'}</span>
      </div>
      <div className="investor-profile-document-heading">
        <div>
          <strong>{requirement.title}</strong>
          <span className="investor-document-filename">{document?.file_name || 'No document uploaded yet'}</span>
        </div>
        <span className={`investor-status investor-status--${status}`}>{statusLabel(status)}</span>
      </div>
      {hasFile && (
        <small className="investor-document-meta">
          {[fileTypeLabel, formatInvestorDocumentSize(document.file_size)]
            .filter(Boolean)
            .join(' · ')}
          {document.uploaded_at && ` · ${new Date(document.uploaded_at).toLocaleDateString('en-IN')}`}
          {!document.is_current && ' · Previous version'}
        </small>
      )}
      {(document?.remarks || requirement.rejection_reason) && (
        <p className="investor-profile-rejection">
          Admin remarks: {document?.remarks || requirement.rejection_reason}
        </p>
      )}
      {feedback && (
        <p className={`investor-document-feedback investor-document-feedback--${feedback.status}`} role={feedback.status === 'error' ? 'alert' : 'status'}>
          {feedback.status === 'success' && <FiCheckCircle />}
          {feedback.status === 'error' && <FiAlertCircle />}
          {feedback.status === 'uploading' && <FiClock />}
          {feedback.message}
        </p>
      )}
      {hasFile && (
        <div className="investor-profile-document-actions">
          <button type="button" onClick={() => onPreview({ ...document, file_type: fileType })} disabled={busy}>
            <FiEye /> {busy ? 'Opening…' : 'Preview'}
          </button>
          <button type="button" onClick={() => onDownload({ ...document, file_type: fileType })} disabled={busy}>
            <FiDownload /> Download
          </button>
        </div>
      )}
    </article>
  );
}

export function InvestorProfilePage() {
  const [profile, setProfile] = useState(null);
  const [draftProfile, setDraftProfile] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [message, setMessage] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [documentFeedback, setDocumentFeedback] = useState({});
  const [previewDocument, setPreviewDocument] = useState(null);
  const [documentAction, setDocumentAction] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isEditing, setIsEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [documentType, setDocumentType] = useState('company_registration');
  const [documentTitle, setDocumentTitle] = useState('');
  const [documentFile, setDocumentFile] = useState(null);
  const [profileImageFile, setProfileImageFile] = useState(null);
  const [profileImagePreview, setProfileImagePreview] = useState('');
  const [profileImageUploading, setProfileImageUploading] = useState(false);
  const [profileImageError, setProfileImageError] = useState('');

  useEffect(() => {
    if (!profileImageFile) {
      setProfileImagePreview('');
      return undefined;
    }
    const previewUrl = URL.createObjectURL(profileImageFile);
    setProfileImagePreview(previewUrl);
    return () => URL.revokeObjectURL(previewUrl);
  }, [profileImageFile]);

  useEffect(() => {
    if (!previewDocument?.localObjectUrl) return undefined;
    return () => URL.revokeObjectURL(previewDocument.preview_url);
  }, [previewDocument]);

  async function refreshProfile() {
    const [savedProfile, savedDocuments] = await Promise.all([
      investorGet('/investor/profile/'),
      investorGet('/investor/documents/'),
    ]);
    setProfile(savedProfile);
    setDocuments(Array.isArray(savedDocuments) ? savedDocuments : []);
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      investorGet('/investor/profile/'),
      investorGet('/investor/documents/'),
    ])
      .then(([savedProfile, savedDocuments]) => {
        if (!active) return;
        setProfile(savedProfile);
        setDocuments(Array.isArray(savedDocuments) ? savedDocuments : []);
      })
      .catch((error) => {
        if (active) setMessage({
          type: 'error',
          text: error.response?.data?.detail || 'Could not load the company profile.',
        });
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  function updateField(event) {
    const { name, value } = event.target;
    setDraftProfile((current) => ({ ...current, [name]: value }));
    setFieldErrors((current) => ({ ...current, [name]: '' }));
  }

  function updateUppercaseField(event) {
    const { name, value } = event.target;
    setDraftProfile((current) => ({ ...current, [name]: value.toUpperCase() }));
    setFieldErrors((current) => ({ ...current, [name]: '' }));
  }

  function startEditing() {
    setDraftProfile({ ...profile });
    setFieldErrors({});
    setMessage(null);
    setIsEditing(true);
  }

  function cancelEditing() {
    setDraftProfile(null);
    setFieldErrors({});
    setMessage(null);
    setProfileImageFile(null);
    setProfileImageError('');
    setIsEditing(false);
  }

  async function resolveDocumentUrl(document, download = false) {
    const query = download ? 'download=1' : 'inline=1';
    const signed = await investorGet(
      `/investor/documents/${document.id}/file/?${query}&signed=1`,
    );
    if (signed.is_local) {
      const file = await investorDownload(
        `/investor/documents/${document.id}/file/?${query}`,
      );
      return URL.createObjectURL(file);
    }
    if (typeof signed.url !== 'string' || !signed.url) {
      throw new Error('Document preview URL is unavailable.');
    }
    return signed.url;
  }

  async function openDocumentPreview(document) {
    setDocumentAction({ id: document.id, type: 'preview' });
    setMessage(null);
    try {
      const previewUrl = await resolveDocumentUrl(document);
      setPreviewDocument({
        ...document,
        preview_url: previewUrl,
        localObjectUrl: previewUrl.startsWith('blob:'),
      });
    } catch (error) {
      const detail = error.response?.data?.detail;
      setMessage({
        type: 'error',
        text: (typeof detail === 'string' && detail) || 'Could not open this document preview.',
      });
    } finally {
      setDocumentAction(null);
    }
  }

  async function downloadDocument(document) {
    setDocumentAction({ id: document.id, type: 'download' });
    setMessage(null);
    let downloadUrl = '';
    let localObjectUrl = false;
    try {
      downloadUrl = await resolveDocumentUrl(document, true);
      localObjectUrl = downloadUrl.startsWith('blob:');
      const anchor = window.document.createElement('a');
      anchor.href = downloadUrl;
      anchor.download = document.file_name || 'company-document';
      anchor.rel = 'noopener noreferrer';
      window.document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      if (localObjectUrl) window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
    } catch (error) {
      if (localObjectUrl) URL.revokeObjectURL(downloadUrl);
      const detail = error.response?.data?.detail;
      setMessage({
        type: 'error',
        text: (typeof detail === 'string' && detail) || 'Could not download this document.',
      });
    } finally {
      setDocumentAction(null);
    }
  }

  async function save(event) {
    event.preventDefault();
    if (!draftProfile || saving) return;
    if (profileImageFile) {
      setProfileImageError('Upload the selected profile image before saving company details, or cancel editing.');
      return;
    }
    if (documentFile) {
      setMessage({ type: 'error', text: 'Upload the selected company document before saving company details.' });
      return;
    }

    const errors = {};
    if (!String(draftProfile.legal_company_name || '').trim()) {
      errors.legal_company_name = 'Enter the legal company name.';
    }
    if (draftProfile.pan_number && !/^[A-Z]{5}[0-9]{4}[A-Z]$/.test(draftProfile.pan_number.trim().toUpperCase())) {
      errors.pan_number = 'Enter PAN in the format ABCDE1234F.';
    }
    if (draftProfile.gst_number && !/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(draftProfile.gst_number.trim().toUpperCase())) {
      errors.gst_number = 'Enter a valid 15-character GSTIN.';
    }
    if (draftProfile.pin_code && !/^[1-9][0-9]{5}$/.test(draftProfile.pin_code.trim())) {
      errors.pin_code = 'Enter a valid 6-digit Indian PIN code.';
    }
    if (Object.keys(errors).length) {
      setFieldErrors(errors);
      setMessage({ type: 'error', text: 'Please correct the highlighted fields before saving.' });
      return;
    }

    const editableFields = [
      'legal_company_name',
      'business_type',
      'registration_number',
      'pan_number',
      'gst_number',
      'registered_address',
      'state',
      'district',
      'city',
      'pin_code',
      'authorised_representative',
      'designation',
    ];
    const changes = Object.fromEntries(
      editableFields
        .map((field) => [field, String(draftProfile[field] ?? '')])
        .filter(([field, value]) => value !== String(profile[field] ?? '')),
    );
    if (!Object.keys(changes).length) {
      setDraftProfile(null);
      setFieldErrors({});
      setIsEditing(false);
      setMessage({
        type: 'success',
        text: 'Company details were unchanged. Any image or document uploads are already saved.',
      });
      return;
    }

    setSaving(true);
    setMessage(null);
    setFieldErrors({});
    try {
      const savedProfile = await investorPatch('/investor/profile/', changes);
      setProfile(savedProfile);
      setDraftProfile(null);
      setIsEditing(false);
      setMessage({
        type: 'success',
        text: savedProfile.missing_company_information?.length
          ? 'Changes saved. Complete the marked company details to finish your profile.'
          : 'Company profile changes saved.',
      });
    } catch (error) {
      const responseData = error.response?.data || {};
      const knownFields = [
        'legal_company_name',
        'business_type',
        'registration_number',
        'pan_number',
        'gst_number',
        'registered_address',
        'state',
        'district',
        'city',
        'pin_code',
        'authorised_representative',
        'designation',
      ];
      const nextErrors = Object.fromEntries(
        knownFields
          .filter((field) => responseData[field])
          .map((field) => [
            field,
            Array.isArray(responseData[field])
              ? responseData[field].join(' ')
              : String(responseData[field]),
          ]),
      );
      setFieldErrors(nextErrors);
      const firstFieldError = Object.values(responseData)
        .flat()
        .find((item) => typeof item === 'string');
      setMessage({
        type: 'error',
        text: (typeof responseData.detail === 'string' && responseData.detail) || firstFieldError || 'Could not save the company profile. Review the highlighted fields.',
      });
    } finally {
      setSaving(false);
    }
  }

  async function uploadDocument(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    if (!documentFile) {
      setDocumentFeedback((current) => ({
        ...current,
        [documentType]: { status: 'error', message: 'Choose a PDF, JPG or PNG document to upload.' },
      }));
      return;
    }
    const form = new FormData();
    form.append('document_type', documentType);
    form.append('title', documentTitle.trim());
    form.append('file', documentFile);
    setUploading(true);
    setDocumentFeedback((current) => ({
      ...current,
      [documentType]: { status: 'uploading', message: 'Uploading document…' },
    }));
    let uploadSaved = false;
    try {
      await investorUpload('/investor/documents/', form);
      uploadSaved = true;
      await refreshProfile();
      formElement.elements.file.value = '';
      setDocumentFile(null);
      setDocumentTitle('');
      setDocumentFeedback((current) => ({
        ...current,
        [documentType]: { status: 'success', message: 'Document uploaded and sent for Admin verification.' },
      }));
      setMessage({ type: 'success', text: 'Document uploaded. Its name, preview and verification status are shown below.' });
    } catch (error) {
      if (uploadSaved) {
        setDocumentFeedback((current) => ({
          ...current,
          [documentType]: { status: 'error', message: 'Upload succeeded, but the document list could not refresh. Reload to confirm.' },
        }));
      } else {
        const responseData = error.response?.data || {};
        const firstFieldError = Object.values(responseData)
          .flat()
          .find((item) => typeof item === 'string');
        setDocumentFeedback((current) => ({
          ...current,
          [documentType]: {
            status: 'error',
            message: (typeof responseData.detail === 'string' && responseData.detail) || firstFieldError || 'Could not upload the document.',
          },
        }));
      }
    } finally {
      setUploading(false);
    }
  }

  async function uploadProfileImage(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    if (!profileImageFile) {
      setProfileImageError('Choose a PNG, JPG or JPEG image to upload.');
      return;
    }
    const form = new FormData();
    form.append('image', profileImageFile);
    setProfileImageUploading(true);
    setProfileImageError('');
    try {
      const savedProfile = await investorUpload('/investor/profile/image/', form);
      setProfile(savedProfile);
      window.dispatchEvent(new CustomEvent('investor-profile-updated', { detail: savedProfile }));
      setDraftProfile((current) => current ? { ...current, has_profile_image: true } : current);
      setProfileImageFile(null);
      formElement.elements.image.value = '';
      setMessage({ type: 'success', text: 'Profile image uploaded and saved.' });
    } catch (error) {
      const responseData = error.response?.data || {};
      const imageError = responseData.image;
      setProfileImageError(
        (Array.isArray(imageError) && imageError.join(' '))
        || (typeof responseData.detail === 'string' && responseData.detail)
        || 'Could not upload the profile image.',
      );
    } finally {
      setProfileImageUploading(false);
    }
  }

  const statusLabel = (value) => ({
    not_submitted: 'Not Submitted',
    not_uploaded: 'Not Uploaded',
    pending: 'Verification Pending',
    under_review: 'Under Review',
    verified: 'Verified',
    rejected: 'Rejected',
    resubmission_required: 'Resubmission Required',
  }[value] || String(value || '').replaceAll('_', ' '));

  const requiredFields = new Set([
    'legal_company_name',
    'business_type',
    'registration_number',
    'pan_number',
    'registered_address',
    'state',
    'district',
    'city',
    'pin_code',
    'authorised_representative',
    'designation',
  ]);
  const missingDraftFields = new Set(
    [...requiredFields].filter((field) => !String(draftProfile?.[field] || '').trim()),
  );
  const fields = [
    ['Legal company name', 'legal_company_name'],
    ['Business type', 'business_type'],
    ['Registration number', 'registration_number'],
    ['PAN', 'pan_number'],
    ['GSTIN', 'gst_number'],
    ['Registered address', 'registered_address'],
    ['State', 'state'],
    ['District', 'district'],
    ['City', 'city'],
    ['PIN code', 'pin_code'],
    ['Authorised representative', 'authorised_representative'],
    ['Designation', 'designation'],
  ];
  const documentTitles = {
    company_registration: 'Company Registration',
    pan: 'PAN',
    gst: 'GSTIN',
    gst_exemption_declaration: 'GSTIN Not Applicable Declaration',
    experience_certificate: 'Experience Certificate',
    technical_certificate: 'Technical Certificate',
    authorised_representative_proof: 'Authorised Representative Proof',
  };
  const currentDocuments = documents.filter((document) => document.is_current);
  const requiredTypes = new Set((profile?.required_documents || []).map((item) => item.document_type));
  const previousDocuments = documents.filter((document) => !document.is_current);

  return (
    <div className="investor-page">
      <PageHeader
        title="Company Profile"
        description="Company verification and reusable registration details."
        action={profile && !loading && (
          <div className="investor-profile-actions">
            {isEditing ? (
              <>
                <button type="button" className="investor-secondary-action" onClick={cancelEditing} disabled={saving || uploading || profileImageUploading}>Cancel</button>
                <button type="submit" className="investor-primary-action" form="investor-profile-form" disabled={saving || uploading || profileImageUploading}>
                  {saving ? 'Saving…' : 'Save Changes'}
                </button>
              </>
            ) : (
              <button type="button" className="investor-primary-action" onClick={startEditing}>Edit Profile</button>
            )}
          </div>
        )}
      />
      {message && <div className={`investor-state investor-state--${message.type}`} role={message.type === 'error' ? 'alert' : 'status'}>{message.text}</div>}
      {loading && <div className="investor-state" role="status">Loading saved company profile…</div>}
      {!loading && profile && (
      <div className="investor-profile-layout">
        <aside className="investor-panel investor-profile-summary">
          {profileImagePreview
            ? <div className="investor-profile-logo"><img className="investor-avatar-image" src={profileImagePreview} alt="Selected company profile" /></div>
            : <InvestorProfileAvatar profile={profile} name={profile?.legal_company_name || 'Investor Company'} className="investor-profile-logo" />}
          {isEditing && (
            <form className="investor-profile-image-form" onSubmit={uploadProfileImage}>
              <label>
                <span>{profile.has_profile_image ? 'Replace company image' : 'Upload company image'}</span>
                <input
                  name="image"
                  type="file"
                  accept=".jpg,.jpeg,.png,image/jpeg,image/png"
                  onChange={(event) => {
                    setProfileImageFile(event.target.files?.[0] || null);
                    setProfileImageError('');
                  }}
                />
              </label>
              {profileImageFile && <small className="investor-selected-file">{profileImageFile.name}</small>}
              <button type="submit" className="investor-secondary-action" disabled={profileImageUploading || saving || uploading}>
                {profileImageUploading ? 'Uploading…' : profile.has_profile_image ? 'Replace Image' : 'Upload Image'}
              </button>
              {profileImageError && <small className="investor-field-error" role="alert">{profileImageError}</small>}
            </form>
          )}
          <h2>{profile?.legal_company_name || 'Investor Company'}</h2>
          <span className={`investor-status investor-status--${profile.verification_status}`}>{statusLabel(profile.verification_status)}</span>
          <strong>{profile.completion_percentage ?? 0}% complete</strong>
          <div className="investor-profile-progress" role="progressbar" aria-valuenow={profile.completion_percentage ?? 0} aria-valuemin="0" aria-valuemax="100">
            <span style={{ width: `${profile.completion_percentage ?? 0}%` }} />
          </div>
          {profile.verification_remarks && <p className="investor-profile-rejection">{profile.verification_remarks}</p>}
          {!!profile.missing_company_information?.length && (
            <div className="investor-profile-checklist">
              <strong>Missing company information</strong>
              <ul>{profile.missing_company_information.map((item) => <li key={item.field}>{item.label}</li>)}</ul>
            </div>
          )}
        </aside>
        <div className="investor-profile-content">
          {isEditing ? (
            <Panel title="Company Information">
              <form id="investor-profile-form" className="investor-form-grid investor-profile-edit-form" onSubmit={save} noValidate>
                {fields.map(([label, field]) => {
                  const isMissing = missingDraftFields.has(field);
                  const fieldError = fieldErrors[field];
                  const fieldValue = draftProfile?.[field] || '';
                  const isWide = field === 'registered_address';
                  return (
                    <label className={`investor-field${isWide ? ' investor-field--wide' : ''}${isMissing ? ' investor-field--missing' : ''}`} key={field}>
                      <span>{label}{requiredFields.has(field) ? ' *' : ''}</span>
                      {field === 'registered_address'
                        ? <textarea name={field} rows="3" value={fieldValue} onChange={updateField} aria-invalid={Boolean(fieldError)} />
                        : (
                          <input
                            name={field}
                            value={fieldValue}
                            onChange={field === 'pan_number' || field === 'gst_number' ? updateUppercaseField : updateField}
                            maxLength={field === 'pan_number' ? 10 : field === 'gst_number' ? 15 : field === 'pin_code' ? 6 : undefined}
                            inputMode={field === 'pin_code' ? 'numeric' : undefined}
                            aria-invalid={Boolean(fieldError)}
                            autoComplete={field === 'legal_company_name' ? 'organization' : undefined}
                          />
                        )}
                      {fieldError
                        ? <small className="investor-field-error">{fieldError}</small>
                        : isMissing
                          ? <small className="investor-field-hint">Required to complete company verification.</small>
                          : null}
                      {field === 'gst_number' && <small className="investor-field-hint">Leave blank if not applicable; upload the not-applicable declaration in Company Documents.</small>}
                    </label>
                  );
                })}
              </form>
            </Panel>
          ) : (
            <Panel title="Company Information">
              <dl className="investor-profile-details">
                {fields.map(([label, field]) => (
                  <div key={field}>
                    <dt>{label}</dt>
                    <dd>{profile[field] || 'Not provided'}</dd>
                  </div>
                ))}
              </dl>
            </Panel>
          )}
          <Panel title="Company Documents">
            {isEditing && (
              <form className="investor-form-grid investor-document-upload-form" onSubmit={uploadDocument}>
                <label className="investor-field"><span>Document type</span><select name="document_type" value={documentType} onChange={(event) => setDocumentType(event.target.value)} required>
                  {Object.entries(documentTitles).map(([value, title]) => (
                    <option value={value} key={value}>{title}{['experience_certificate', 'technical_certificate'].includes(value) ? ' (optional)' : ''}</option>
                  ))}
                </select></label>
                <label className="investor-field"><span>Document title</span><input name="title" value={documentTitle} onChange={(event) => setDocumentTitle(event.target.value)} required maxLength="200" /></label>
                <label className="investor-upload-row">
                  <span>PDF, JPG or PNG file (max 10 MB)</span>
                  <input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" onChange={(event) => setDocumentFile(event.target.files?.[0] || null)} />
                  <b><FiUpload /> Choose file</b>
                </label>
                {documentFile && <p className="investor-selected-file">{documentFile.name}</p>}
                <button type="submit" className="investor-primary-action" disabled={uploading}>{uploading ? 'Uploading…' : 'Upload / Replace Document'}</button>
              </form>
            )}
            <div className="investor-profile-requirements">
              <h3>Required document status</h3>
              {profile.required_documents?.map((item) => (
                <div className="investor-profile-requirement" key={item.document_type}>
                  <span>{item.title}</span>
                  <strong className={`investor-status investor-status--${item.status}`}>{statusLabel(item.status)}</strong>
                  {item.rejection_reason && <p className="investor-profile-rejection">{item.rejection_reason}</p>}
                </div>
              ))}
              {!!profile.pending_documents?.length && <p>Documents waiting for Admin review: {profile.pending_documents.map((item) => item.title).join(', ')}</p>}
              {!!profile.rejected_documents?.length && <p className="investor-profile-rejection">Rejected documents must be replaced: {profile.rejected_documents.map((item) => item.title).join(', ')}</p>}
              <p>Experience and technical certificates are optional unless an approved tender policy requires them.</p>
            </div>
            <div className="investor-profile-document-list">
              <h3>Company document cards</h3>
              <div className="investor-document-grid">
                {(profile.required_documents || []).map((requirement) => (
                  <InvestorDocumentCard
                    key={requirement.document_type}
                    requirement={requirement}
                    document={currentDocuments.find((item) => item.document_type === requirement.document_type)}
                    feedback={documentFeedback[requirement.document_type]}
                    busy={documentAction?.id === currentDocuments.find((item) => item.document_type === requirement.document_type)?.id}
                    statusLabel={statusLabel}
                    onPreview={openDocumentPreview}
                    onDownload={downloadDocument}
                  />
                ))}
                {currentDocuments
                  .filter((document) => !requiredTypes.has(document.document_type))
                  .map((document) => (
                    <InvestorDocumentCard
                      key={document.id}
                      requirement={{ document_type: document.document_type, title: documentTitles[document.document_type] || document.title, status: document.status }}
                      document={document}
                      feedback={documentFeedback[document.document_type]}
                      busy={documentAction?.id === document.id}
                      statusLabel={statusLabel}
                      onPreview={openDocumentPreview}
                      onDownload={downloadDocument}
                    />
                  ))}
              </div>
              {!!previousDocuments.length && (
                <details className="investor-document-history">
                  <summary>Previous document versions ({previousDocuments.length})</summary>
                  <div className="investor-document-grid">
                    {previousDocuments.map((document) => (
                      <InvestorDocumentCard
                        key={document.id}
                        requirement={{ document_type: document.document_type, title: document.title, status: document.status }}
                        document={document}
                        busy={documentAction?.id === document.id}
                        statusLabel={statusLabel}
                        onPreview={openDocumentPreview}
                        onDownload={downloadDocument}
                      />
                    ))}
                  </div>
                </details>
              )}
              {!documents.length && <p>No company documents uploaded yet. Use Edit Profile to add documents.</p>}
            </div>
          </Panel>
        </div>
      </div>
      )}
      {previewDocument && (
        <div className="investor-document-viewer-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setPreviewDocument(null);
        }}>
          <section className="investor-document-viewer" role="dialog" aria-modal="true" aria-labelledby="investor-document-preview-title">
            <header>
              <div><span>Company document</span><strong id="investor-document-preview-title">{previewDocument.file_name}</strong></div>
              <div>
                <button type="button" onClick={() => downloadDocument(previewDocument)} disabled={documentAction?.id === previewDocument.id}>
                  <FiDownload /> Download
                </button>
                <button type="button" onClick={() => setPreviewDocument(null)} aria-label="Close document preview"><FiX /></button>
              </div>
            </header>
            <div className="investor-document-viewer-canvas">
              {previewDocument.file_type === 'application/pdf'
                ? <iframe title={`Preview ${previewDocument.file_name}`} src={apiFileUrl(previewDocument.preview_url)} />
                : previewDocument.file_type?.startsWith('image/')
                  ? <img src={apiFileUrl(previewDocument.preview_url)} alt={previewDocument.file_name} />
                  : <div><FiFileText /><strong>Preview not available</strong><span>Download the file to view this document.</span></div>}
            </div>
            <footer><strong>{previewDocument.title}</strong><span>{previewDocument.file_name}</span></footer>
          </section>
        </div>
      )}
    </div>
  );
}

export function InvestorNotificationsPage() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    investorGet('/investor/notifications/')
      .then(setRows)
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load notifications.'));
  }, []);

  async function markAsRead(notificationId) {
    setError('');
    try {
      await investorPost(`/investor/notifications/${notificationId}/read/`, {});
      setRows((current) => current.map((row) => (
        row.id === notificationId ? { ...row, is_read: true } : row
      )));
      window.dispatchEvent(new Event('investor-notifications-updated'));
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not mark notification as read.');
    }
  }

  return (
    <div className="investor-page">
      <PageHeader title="Notifications" description="Investor-specific tender, bid and account updates." />
      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      <Panel title="Notification History">
        {rows.map((row) => <article className="investor-notification" key={row.id}>
          <strong>{row.title}</strong>
          <p>{row.message}</p>
          <small>{row.created_at?.slice(0, 16)}</small>
          {row.url && <Link to={row.url}>{row.corrigendum_id ? 'Open amendment' : 'Open tender'}</Link>}
          {!row.is_read && <button type="button" onClick={() => markAsRead(row.id)}>Mark as read</button>}
        </article>)}
        {!rows.length && !error && <p>No notifications.</p>}
      </Panel>
    </div>
  );
}

export function InvestorSupportPage() {
  const [rows, setRows] = useState([]);
  const [message, setMessage] = useState('');
  function load() { investorGet('/investor/support/').then(setRows).catch(() => setRows([])); }
  useEffect(load, []);
  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const category = String(form.get('category') || '').trim();
    const subject = String(form.get('subject') || '').trim();
    const description = String(form.get('description') || '').trim();
    if (!category || !subject || !description) {
      setMessage('Category, subject and description are required.');
      return;
    }
    await investorPost('/investor/support/', {
      category,
      subject,
      description,
    }).then(() => { setMessage('Support ticket created.'); load(); }).catch((error) => setMessage(error.response?.data?.detail || 'Could not create ticket.'));
  }
  return (
    <div className="investor-page">
      <PageHeader title="Help & Support" description="Account, tender and bid support tickets." />
      {message && <div className="investor-state">{message}</div>}
      <Panel title="Create Ticket">
        <form className="investor-form-grid" onSubmit={submit}>
          <label className="investor-field"><span>Category</span><select name="category"><option>Account / Registration</option><option>Verification</option><option>Tender documents</option><option>Bid submission</option><option>Technical issue</option><option>Other</option></select></label>
          <label className="investor-field"><span>Subject</span><input name="subject" required /></label>
          <label className="investor-field investor-field--wide"><span>Description</span><textarea name="description" rows="5" required /></label>
          <button type="submit" className="investor-primary-action">Create Ticket</button>
        </form>
      </Panel>
      <Panel title="My Tickets">
        {rows.map((row) => <p key={row.id}>{row.subject} — {row.status}</p>)}
        {!rows.length && <p>No support tickets.</p>}
      </Panel>
    </div>
  );
}

export function InvestorSavedTendersPage() {
  const [rows, setRows] = useState([]);
  const [message, setMessage] = useState('');
  function load() {
    investorGet('/investor/saved-tenders/')
      .then(setRows)
      .catch((error) => setMessage(error.response?.data?.detail || 'Could not load saved tenders.'));
  }
  useEffect(load, []);
  async function remove(tenderId) {
    await investorDelete(`/investor/saved-tenders/${tenderId}/`)
      .then(load)
      .catch((error) => setMessage(error.response?.data?.detail || 'Could not remove tender.'));
  }
  return (
    <div className="investor-page">
      <PageHeader title="Saved Tenders" description="Bookmarked tender opportunities." />
      {message && <div className="investor-state">{message}</div>}
      <div className="investor-tender-grid">
        {rows.map((row) => {
          const uploadedBoq = findBoqAttachment(row.tender.attachments || []);
          return (
            <article className="investor-tender-card" key={row.id}>
              <div className="investor-tender-card-heading"><span>{row.tender.tender_reference}</span><button type="button" onClick={() => remove(row.tender.id)}>Remove</button></div>
              <h2>{row.tender.tender_title}</h2>
              <p>{row.tender.organisation_name}</p>
              <div className="investor-tender-card-actions">
                <Link className="investor-secondary-action" to={`/investor/tenders/${row.tender.id}/document`} state={{ returnTo: '/investor/saved' }}>Document</Link>
                {(uploadedBoq || row.tender.boq) && (
                  <Link className="investor-secondary-action" to={uploadedBoq ? `/investor/tenders/${row.tender.id}/document?doc=boq` : `/investor/tenders/${row.tender.id}#boq`} state={{ returnTo: '/investor/saved' }}>BOQ</Link>
                )}
                <Link to={`/investor/tenders/${row.tender.id}`} className="investor-primary-action">View Details</Link>
              </div>
            </article>
          );
        })}
      </div>
      {!rows.length && <div className="investor-empty">No saved tenders.</div>}
    </div>
  );
}

function TenderResourceLinks({
  tenderId,
  tenderReference = '',
  attachments = [],
  boq,
  boqHref,
  boqState = { returnTo: '/investor/applications' },
  cancelled = false,
}) {
  const [downloadingId, setDownloadingId] = useState(null);
  const [downloadError, setDownloadError] = useState('');
  const uploadedBoq = findBoqAttachment(attachments);

  async function downloadAttachment(attachment) {
    if (downloadingId) return;
    setDownloadingId(attachment.id);
    setDownloadError('');
    try {
      const blob = await investorDownload(
        `/investor/tenders/${tenderId}/document/?attachment_id=${attachment.id}&download=1`,
      );
      triggerBlobDownload(blob, buildAttachmentFilename({ tender_reference: tenderReference, id: tenderId }, attachment));
    } catch (error) {
      setDownloadError(error.response?.data?.detail || 'Could not download this tender document.');
    } finally {
      setDownloadingId(null);
    }
  }

  async function downloadBoqFile() {
    if (downloadingId) return;
    const targetId = uploadedBoq ? `boq-${uploadedBoq.id}` : 'boq-generated';
    setDownloadingId(targetId);
    setDownloadError('');
    try {
      if (uploadedBoq) {
        const blob = await investorDownload(
          `/investor/tenders/${tenderId}/document/?attachment_id=${uploadedBoq.id}&download=1`,
        );
        triggerBlobDownload(blob, buildAttachmentFilename({ tender_reference: tenderReference, id: tenderId }, uploadedBoq));
      } else if (boq) {
        const blob = await investorDownload(`/investor/tenders/${tenderId}/boq/download/`);
        triggerBlobDownload(blob, `${tenderReference || tenderId}-BOQ.xlsx`);
      }
    } catch (error) {
      setDownloadError(error.response?.data?.detail || 'Could not download the tender BOQ.');
    } finally {
      setDownloadingId(null);
    }
  }

  return (
    <div className="investor-tender-resources">
      <div className="investor-tender-resource-actions">
        {cancelled
          ? <span className="investor-tender-resource-muted">Tender document unavailable for cancelled tender</span>
          : <Link className="investor-tender-resource-link" to={`/investor/tenders/${tenderId}/document?doc=tender_document`} state={{ returnTo: '/investor/applications' }}>
            <FiFileText aria-hidden="true" /> Tender Document
          </Link>}
        {uploadedBoq && !cancelled ? (
          <div className="investor-tender-resource-link investor-tender-resource-link--boq">
            <span><FiFileText aria-hidden="true" /> Tender BOQ</span>
            <div>
              <Link to={`/investor/tenders/${tenderId}/document?doc=boq`} state={{ returnTo: '/investor/applications' }}>View</Link>
              <button
                type="button"
                className="investor-link-button"
                disabled={downloadingId === `boq-${uploadedBoq.id}`}
                onClick={downloadBoqFile}
              >
                {downloadingId === `boq-${uploadedBoq.id}` ? 'Downloading…' : 'Download BOQ'}
              </button>
            </div>
          </div>
        ) : boq && !cancelled ? (
          <div className="investor-tender-resource-link investor-tender-resource-link--boq">
            <span><FiFileText aria-hidden="true" /> Tender BOQ</span>
            <div>
              <Link to={`/investor/tenders/${tenderId}#boq`} state={boqState}>View</Link>
              <button
                type="button"
                className="investor-link-button"
                disabled={downloadingId === 'boq-generated'}
                onClick={downloadBoqFile}
              >
                {downloadingId === 'boq-generated' ? 'Downloading…' : 'Download BOQ'}
              </button>
            </div>
          </div>
        ) : (
          <span className="investor-tender-resource-muted">
            <FiFileText aria-hidden="true" /> BOQ not published yet
          </span>
        )}
        {boqHref && (boq || uploadedBoq) && (
          <Link className="investor-tender-resource-link" to={boqHref} state={boqState}>
            <FiFileText aria-hidden="true" /> My Submitted BOQ
          </Link>
        )}
      </div>
      {downloadError && <p className="investor-state investor-state--error" role="alert">{downloadError}</p>}
      {attachments.length > 0 && (
        <details className="investor-tender-other-files">
          <summary>Uploaded tender documents ({attachments.length})</summary>
          {attachments.map((attachment) => (
            <div key={attachment.id}>
              <span>{attachment.title}</span>
              <Link to={`/investor/tenders/${tenderId}/document?attachment=${attachment.id}`} state={{ returnTo: '/investor/applications' }}>View</Link>
              <button type="button" disabled={downloadingId === attachment.id} onClick={() => downloadAttachment(attachment)}>
                {downloadingId === attachment.id ? 'Downloading…' : 'Download'}
              </button>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}

function InvestorRegisteredTenderCard({ registration }) {
  const tenderUrl = `/investor/tenders/${registration.tender_id}`;
  const paymentUrl = `${tenderUrl}/registration-payment`;
  const approved = registration.payment_status === 'approved';
  const cancelled = registration.phase === 'cancelled';
  const canApply = approved && registration.phase === 'open';
  const applyLabel = registration.has_application_draft ? 'Continue Application' : 'Apply';
  const unavailableLabel = cancelled
    ? 'Tender Cancelled'
    : approved && registration.phase === 'upcoming'
      ? 'Apply When Tender Opens'
      : approved
        ? 'Application Closed'
        : 'Apply After Registration Approval';
  const statusLabel = cancelled
    ? 'Tender cancelled'
    : registration.payment_status?.replaceAll('_', ' ') || 'Pending';

  return (
    <article className={`investor-registered-tender-card ${cancelled ? 'investor-registered-tender-card--cancelled' : ''}`}>
      <header className="investor-registered-tender-heading">
        <span>{registration.tender_reference}</span>
        <span className={`investor-registration-badge ${approved ? 'investor-registration-badge--approved' : ''}`}>
          {statusLabel}
        </span>
      </header>
      <h3>{registration.tender_title}</h3>
      <p className="investor-registered-tender-organisation">{registration.organisation_name}</p>
      <div className="investor-registered-tender-facts">
        <div><span>Registration fee</span><strong>
          {registration.fee_amount
            ? `₹${Number(registration.fee_amount).toLocaleString('en-IN')}`
            : 'Fee not assigned'}
        </strong></div>
        <div><span>Registration deadline</span><strong>{formatRegistrationDeadline(registration.opening_time)}</strong></div>
        <div><span>Bid submission deadline</span><strong>{registration.deadline?.replace('T', ' ').slice(0, 16) || 'Not set'}</strong></div>
      </div>
      <TenderResourceLinks
        tenderId={registration.tender_id}
        tenderReference={registration.tender_reference}
        attachments={registration.attachments || []}
        boq={registration.boq}
        cancelled={cancelled}
      />
      <footer className="investor-registered-tender-actions">
        {!cancelled && <Link className="investor-secondary-action" to={tenderUrl} state={{ returnTo: '/investor/applications' }}>Tender Details</Link>}
        {canApply ? (
          <Link className="investor-primary-action" to={`${tenderUrl}/apply`} state={{ returnTo: '/investor/applications' }}>{applyLabel}</Link>
        ) : (
          <button type="button" className="investor-primary-action" disabled>{unavailableLabel}</button>
        )}
        {!approved && !cancelled && (
          <Link className="investor-tender-payment-link" to={paymentUrl} state={{ returnTo: '/investor/applications' }}>Review Registration Payment</Link>
        )}
      </footer>
    </article>
  );
}

function InvestorSubmittedApplicationCard({ application }) {
  return (
    <article className="investor-registered-tender-card investor-submitted-application-card">
      <header className="investor-registered-tender-heading">
        <span>{application.bid_reference}</span>
        <span className="investor-registration-badge">
          {application.status?.replaceAll('_', ' ')}
        </span>
      </header>
      <h3>{application.tender_title}</h3>
      <p className="investor-registered-tender-organisation">
        {application.tender_reference} · {application.organisation_name}
      </p>
      <div className="investor-registered-tender-facts">
        <div><span>Submitted</span><strong>{application.submission_time?.replace('T', ' ').slice(0, 16) || '—'}</strong></div>
        <div><span>Registration deadline</span><strong>{formatRegistrationDeadline(application.registration_deadline)}</strong></div>
        <div><span>Bid submission deadline</span><strong>{application.deadline?.replace('T', ' ').slice(0, 16) || 'Not set'}</strong></div>
      </div>
      <TenderResourceLinks
        tenderId={application.tender_id}
        tenderReference={application.tender_reference}
        attachments={application.attachments || []}
        boq={application.boq}
        boqHref={`/investor/applications/${application.id}/boq`}
      />
      {application.documents?.length > 0 && (
        <details className="investor-submitted-documents">
          <summary>Submitted documents ({application.documents.length})</summary>
          {application.documents.map((document) => (
            <div key={document.id}>
              <span>{document.title}</span>
              <small>{document.category}</small>
            </div>
          ))}
        </details>
      )}
      <footer className="investor-registered-tender-actions">
        <Link className="investor-secondary-action" to={`/investor/history/${application.id}`}>Status</Link>
      </footer>
    </article>
  );
}

export function InvestorApplicationsPage() {
  const [rows, setRows] = useState([]);
  const [registrations, setRegistrations] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    Promise.all([
      investorGet('/investor/applications/'),
      investorGet('/investor/registration-payments/'),
    ])
      .then(([applications, tenderRegistrations]) => {
        setRows(applications);
        setRegistrations(tenderRegistrations.filter((registration) => !registration.has_applied));
      })
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load applications.'))
      .finally(() => setLoading(false));
  }, []);
  return (
    <div className="investor-page">
      <PageHeader title="My Applications" description="Registered tenders, documents, BOQs, and submitted applications—all together." />
      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      {loading ? (
        <div className="investor-state">Loading your registered tenders and applications…</div>
      ) : (
        <>
          <Panel title={`Registered Tenders (${registrations.length})`}>
            {registrations.length ? (
              <div className="investor-registered-tender-grid">
                {registrations.map((registration) => (
                  <InvestorRegisteredTenderCard key={registration.registration_id} registration={registration} />
                ))}
              </div>
            ) : (
              <div className="investor-empty">
                No registered tenders to track. <Link to="/investor/tenders">Browse Tenders</Link>
              </div>
            )}
          </Panel>
          <Panel title={`Submitted Applications (${rows.length})`}>
            {rows.length ? (
              <div className="investor-registered-tender-grid">
                {rows.map((application) => (
                  <InvestorSubmittedApplicationCard key={application.id} application={application} />
                ))}
              </div>
            ) : (
              <div className="investor-empty">No submitted applications yet.</div>
            )}
          </Panel>
        </>
      )}
    </div>
  );
}

function Panel({ title, action, children }) {
  return (
    <section className="investor-panel">
      <header><h2>{title}</h2>{action}</header>
      {children}
    </section>
  );
}

export function InvestorTendersPage() {
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [location, setLocation] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const params = new URLSearchParams();
    if (search) params.set('search', search);
    if (category) params.set('category', category);
    if (location) params.set('location', location);
    investorGet(`/investor/tenders/${params.toString() ? `?${params}` : ''}`)
      .then((data) => setRows(Array.isArray(data) ? data : data.results || []))
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load tenders.'));
  }, [search, category, location]);

  return (
    <div className="investor-page">
      <PageHeader title="Browse Tenders" description="Published opportunities available for Investor participation." />
      {error && <div className="investor-state">{error}</div>}
      <div className="investor-filter-bar">
        <label><FiSearch /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search tender ID, title or organisation" /></label>
        <select value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="">All categories</option>
          <option>Lift Installation</option>
          <option>Lift Annual Maintenance</option>
          <option>Lift AMC</option>
          <option>Lift Modernisation</option>
          <option>Escalator Installation</option>
          <option>Escalator Maintenance</option>
          <option>Safety Inspection / Audit</option>
          <option>Lift Spare Parts</option>
          <option>Car Stacker</option>
          <option>Scissor Lift</option>
          <option>Hydraulic Lift</option>
          <option>Moving Walk</option>
          <option>Travelator</option>
          <option>Other</option>
        </select>
        <input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Location" />
      </div>
      <div className="investor-tender-grid">
        {rows.map((tender) => <InvestorTenderCard key={tender.id} tender={tender} />)}
      </div>
      {!rows.length && <div className="investor-empty">No published tenders are currently available.</div>}
    </div>
  );
}

export function InvestorTenderDetailsPage() {
  const { tenderId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const [data, setData] = useState(null);
  const [message, setMessage] = useState('');
  const [showBOQSheet, setShowBOQSheet] = useState(false);
  const [showUploadedBOQ, setShowUploadedBOQ] = useState(false);
  const [downloadingAttachmentId, setDownloadingAttachmentId] = useState(null);
  const [boqDownloading, setBoqDownloading] = useState(false);
  const [boqDownloadError, setBoqDownloadError] = useState('');
  const uploadedBoq = findBoqAttachment(data?.attachments || []);
  useEffect(() => {
    investorGet(`/investor/tenders/${tenderId}/`)
      .then(setData)
      .catch((error) => setMessage(error.response?.data?.detail || 'Could not load tender.'));
  }, [tenderId]);
  useEffect(() => {
    if (!data || !window.location.hash) return;
    if (decodeURIComponent(window.location.hash.slice(1)) === 'boq') {
      if (uploadedBoq) {
        setShowUploadedBOQ(true);
        return;
      }
      if (data.boq) {
        setShowBOQSheet(true);
        return;
      }
    }
    const target = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
    target?.scrollIntoView();
  }, [data, uploadedBoq]);

  const loadUploadedBOQ = useCallback(() => {
    if (!uploadedBoq) return Promise.resolve(new Blob());
    return investorDownload(
      `/investor/tenders/${tenderId}/document/?attachment_id=${uploadedBoq.id}`,
    );
  }, [tenderId, uploadedBoq]);

  async function downloadUploadedAttachment(attachment) {
    if (downloadingAttachmentId) return;
    setDownloadingAttachmentId(attachment.id);
    setMessage('');
    try {
      const blob = await investorDownload(
        `/investor/tenders/${tenderId}/document/?attachment_id=${attachment.id}&download=1`,
      );
      triggerBlobDownload(blob, buildAttachmentFilename(data?.tender, attachment));
    } catch (error) {
      setMessage(error.response?.data?.detail || 'Could not download this tender document.');
    } finally {
      setDownloadingAttachmentId(null);
    }
  }

  function apply(openBoq = false) {
    navigate(`/investor/tenders/${tenderId}/apply`, {
      state: {
        returnTo: `/investor/tenders/${tenderId}`,
        openBoq,
        parentReturnTo: location.state?.returnTo === '/investor/applications'
          ? '/investor/applications'
          : '/investor/tenders',
      },
    });
  }

  async function saveTender() {
    await investorPost(`/investor/saved-tenders/${tenderId}/`, {})
      .then(() => setMessage('Tender saved.'))
      .catch((error) => setMessage(error.response?.data?.detail || 'Could not save tender.'));
  }

  async function downloadBOQ() {
    setBoqDownloading(true);
    setBoqDownloadError('');
    try {
      if (uploadedBoq) {
        const file = await investorDownload(
          `/investor/tenders/${tenderId}/document/?attachment_id=${uploadedBoq.id}&download=1`,
        );
        triggerBlobDownload(file, buildAttachmentFilename(data?.tender, uploadedBoq));
      } else {
        const file = await investorDownload(`/investor/tenders/${tenderId}/boq/download/`);
        triggerBlobDownload(file, `${data.tender.tender_reference || tenderId}-BOQ.xlsx`);
      }
    } catch (error) {
      setBoqDownloadError(error.response?.data?.detail || 'Could not download the BOQ. Please try again.');
    } finally {
      setBoqDownloading(false);
    }
  }

  if (!data && !message) return <div className="investor-page"><div className="investor-state">Loading tender details...</div></div>;
  if (!data) return <div className="investor-page"><div className="investor-state investor-state--error">{message}</div></div>;
  const tender = data.tender;
  const paymentApproved = tender.is_registered || tender.registration_payment_status === 'approved';
  const paymentStatus = tender.registration_payment_status || '';
  const tenderAttachments = data.attachments || [];
  const returnToApplications = location.state?.returnTo === '/investor/applications';
  const backPath = returnToApplications ? '/investor/applications' : '/investor/tenders';
  return (
    <div className="investor-page">
      <PageHeader
        title={tender.tender_title}
        description={`${tender.tender_reference} • ${tender.organisation_name}`}
        action={(
          <div className="investor-tender-detail-header-actions">
            <Link className="investor-secondary-action" to={backPath}>
              {returnToApplications ? 'Back to My Applications' : 'Back to Browse Tenders'}
            </Link>
            <button type="button" className="investor-secondary-action" onClick={saveTender}><FiStar /> Save</button>
          </div>
        )}
      />
      {message && <div className="investor-state">{message}</div>}
      <div className="investor-detail-layout">
        <section className="investor-panel investor-detail-main">
          <header><h2>Tender Overview</h2></header>
          <div className="investor-detail-grid">
            <div><span>Organisation</span><strong>{tender.organisation_name}</strong></div>
            <div><span>Work category</span><strong>{tender.work_category || 'Not specified'}</strong></div>
            <div><span>Location</span><strong>{tender.project_location || 'Not specified'}</strong></div>
            <div><span>Registration deadline</span><strong>{formatRegistrationDeadline(tender.bid_submission_start)}</strong></div>
            <div><span>Bid submission deadline</span><strong>{tender.bid_submission_deadline?.replace('T', ' ').slice(0, 16) || 'Not set'}</strong></div>
          </div>
          <div className="investor-detail-copy">
            <h3>Official Tender Document</h3>
            <p>View, print or download the latest published tender document and approved amendments.</p>
            <Link
              className="investor-secondary-action"
              to={`/investor/tenders/${tenderId}/document`}
              state={{
                returnTo: `/investor/tenders/${tenderId}`,
                parentReturnTo: returnToApplications ? '/investor/applications' : '/investor/tenders',
              }}
            >
              <FiFileText aria-hidden="true" /> View Tender Document
            </Link>
          </div>
          <div className="investor-detail-copy"><h3>Description</h3><p>{tender.description || 'No description provided.'}</p></div>
          <div className="investor-detail-copy">
            <h3>Current tender conditions</h3>
            {[
              ['Scope of work', tender.detailed_work_description],
              ['Technical specifications', tender.technical_specifications],
              ['Safety and inspection requirements', tender.safety_requirements],
              ['Applicable standards', tender.inspection_requirements],
              ['Minimum relevant experience', tender.minimum_experience],
              ['Experience categories', tender.similar_work_experience],
              ['Technical manpower', tender.technical_manpower],
              ['Eligibility criteria', tender.other_eligibility],
              ['Required licences', tender.required_licences],
              ['Required certifications', tender.required_certifications],
              ['Financial eligibility', tender.financial_eligibility],
              ['Commercial conditions', [tender.tender_fee && `Tender fee: ${tender.tender_fee}`, tender.emd_amount && `EMD: ${tender.emd_amount}`, tender.payment_terms, tender.commercial_conditions].filter(Boolean).join('\n')],
            ].filter(([, value]) => value).map(([label, value]) => <div className="investor-condition" key={label}><h4>{label}</h4><p style={{ whiteSpace: 'pre-line' }}>{value}</p></div>)}
          </div>
          {data.equipment?.length > 0 && (
            <div className="investor-detail-copy"><h3>Equipment</h3>{data.equipment.map((item) => <p key={item.id}>{item.equipment_type}: {item.quantity} unit(s), {item.rated_capacity || 'capacity not specified'}</p>)}</div>
          )}
          {tenderAttachments.length > 0 && (
            <div className="investor-detail-copy">
              <h3>Uploaded tender documents</h3>
              {tenderAttachments.map((item) => (
                <div key={item.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '10px', marginBottom: '8px' }}>
                  <span>{item.title}</span>
                  <Link
                    className="investor-secondary-action"
                    to={`/investor/tenders/${tenderId}/document?attachment=${item.id}`}
                    state={{
                      returnTo: `/investor/tenders/${tenderId}`,
                      parentReturnTo: returnToApplications ? '/investor/applications' : '/investor/tenders',
                    }}
                  >
                    <FiEye aria-hidden="true" /> View
                  </Link>
                  <button
                    type="button"
                    className="investor-secondary-action"
                    disabled={downloadingAttachmentId === item.id}
                    onClick={() => downloadUploadedAttachment(item)}
                  >
                    <FiDownload aria-hidden="true" /> {downloadingAttachmentId === item.id ? 'Downloading…' : 'Download'}
                  </button>
                </div>
              ))}
            </div>
          )}
          <div className="investor-detail-copy" id="boq">
            <div className="investor-boq-heading">
              <div>
                <h3>Bill of Quantities (BOQ)</h3>
                {uploadedBoq ? (
                  <p>{uploadedBoq.title} · Uploaded with tender</p>
                ) : data.boq ? (
                  <p>{data.boq.contract_number || 'No contract number'} · {data.boq.items.length} items · Published {data.boq.finalized_at?.slice(0, 10) || ''}</p>
                ) : null}
              </div>
              {(uploadedBoq || data.boq) && (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                  <button
                    type="button"
                    className="investor-secondary-action"
                    disabled={boqDownloading}
                    onClick={downloadBOQ}
                  >
                    <FiDownload aria-hidden="true" /> {boqDownloading ? 'Downloading…' : 'Download BOQ'}
                  </button>
                  <button
                    type="button"
                    className="investor-primary-action"
                    onClick={() => {
                      if (uploadedBoq) {
                        setShowUploadedBOQ(true);
                        return;
                      }
                      if (data.application) {
                        navigate(`/investor/applications/${data.application.id}/boq`, {
                          state: { returnTo: `/investor/tenders/${tenderId}` },
                        });
                        return;
                      }
                      setShowBOQSheet(true);
                    }}
                  >
                    View BOQ
                  </button>
                </div>
              )}
            </div>
            {boqDownloadError && <p className="investor-state investor-state--error" role="alert">{boqDownloadError}</p>}
            {!uploadedBoq && !data.boq && <p>The BOQ document will be available here when it is published.</p>}
          </div>
          {data.result && (
            <div className="investor-detail-copy investor-result-card" id="result">
              <h3>Final Tender Result</h3>
              <p>Award approved on {data.result.award_date || 'the date shown in the award record'}.</p>
              {data.result.your_outcome === 'awarded' && <strong>Your application was selected for award.</strong>}
              {data.result.your_outcome === 'not_selected' && <strong>Your application was not selected for award.</strong>}
              {data.result.your_outcome === 'no_application' && <strong>No application is linked to your account for this tender.</strong>}
            </div>
          )}
          <div className="investor-detail-copy investor-amendments" id="amendments">
            <h3>Corrigendum / Amendments</h3>
            {data.corrigenda?.length ? data.corrigenda.map((item, index) => (
              <article className={`investor-amendment-card ${index === 0 ? 'investor-amendment-card--latest' : ''}`} key={item.id} id={`amendment-${item.id}`}>
                <header><strong>Amendment No. {item.amendment_number}{index === 0 ? ' · Latest' : ''}</strong><span>{item.issue_date} · {item.amendment_type?.replaceAll('_', ' ')}</span></header>
                <p><b>Reason:</b> {item.reason}</p>
                <p><b>Details:</b> {item.details}</p>
                {Object.keys(item.new_values || {}).length > 0 && (
                  <div className="investor-table-wrap">
                    <table className="investor-table"><thead><tr><th>Changed field</th><th>Original</th><th>Revised</th></tr></thead>
                      <tbody>{Object.entries(item.new_values).map(([field, value]) => (
                        <tr key={field}><td>{field.replaceAll('_', ' ')}</td><td>{item.previous_values?.[field] || 'Not set'}</td><td>{String(value)}</td></tr>
                      ))}</tbody>
                    </table>
                  </div>
                )}
                {item.deadline_change_explanation && <p><b>Deadline change explanation:</b> {item.deadline_change_explanation}</p>}
                {item.revised_bid_submission_deadline && <p><b>Revised deadline:</b> {item.revised_bid_submission_deadline.replace('T', ' ').slice(0, 16)}</p>}
                {item.revised_document_url && <p><a href={apiFileUrl(`${item.revised_document_url}?download=1`)} target="_blank" rel="noreferrer">{item.revised_document_title || 'Download revised tender document'}</a></p>}
                {item.replaces_attachment && <p><b>Replaces:</b> {item.replaces_attachment.title}</p>}
                {item.supporting_documents?.map((document) => <p key={document.id}><a href={apiFileUrl(`${document.download_url}?download=1`)} target="_blank" rel="noreferrer">{document.title}</a></p>)}
              </article>
            )) : <p>No published amendments for this tender.</p>}
          </div>
        </section>
        <aside className="investor-panel" id="application">
          <header><h2>Application</h2></header>
          <div className="investor-application-summary">
            {data.application ? (
              <>
                <span>Existing application</span>
                <strong>{data.application.bid_reference}</strong>
                <small>Status: {data.application.status}</small>
                <Link to={`/investor/applications`} className="investor-primary-action">Open Application</Link>
              </>
            ) : (
              <>
                <span>{tender.phase === 'upcoming'
                  ? 'Tender has not opened'
                  : tender.has_application_draft ? 'Draft in progress' : 'Not applied'}</span>
                <strong>Review tender conditions and payment status before applying</strong>
                {paymentApproved && tender.phase === 'open' ? (
                  <button type="button" className="investor-primary-action" onClick={apply}>
                    {tender.has_application_draft ? 'Continue Application' : 'Apply for Tender'}
                  </button>
                ) : paymentApproved && tender.phase === 'upcoming' ? (
                  <button type="button" className="investor-primary-action" disabled>
                    Apply when tender opens
                  </button>
                ) : paymentStatus ? (
                  <Link className="investor-primary-action" to={`/investor/tenders/${tenderId}/registration-payment`}>
                    {paymentStatus === 'verification_pending'
                      ? 'Payment Under Review'
                      : paymentStatus === 'rejected' || paymentStatus === 'resubmission_required'
                        ? 'Fix Payment'
                        : 'Payment Pending'}
                  </Link>
                ) : tender.phase === 'open' ? (
                  <button type="button" className="investor-primary-action" disabled>
                    Registration Closed
                  </button>
                ) : (
                  <button type="button" className="investor-primary-action" disabled>
                    Applications not open
                  </button>
                )}
              </>
            )}
          </div>
        </aside>
      </div>
      {showUploadedBOQ && uploadedBoq && (
        <UploadedBOQModal
          tender={tender}
          attachment={uploadedBoq}
          loadBlob={loadUploadedBOQ}
          onClose={() => setShowUploadedBOQ(false)}
        />
      )}
      {showBOQSheet && data.boq && (
        <BOQSheet
          tender={tender}
          boq={data.boq}
          editable={false}
          onClose={() => {
            setShowBOQSheet(false);
          }}
          onDownload={downloadBOQ}
          downloading={boqDownloading}
          downloadError={boqDownloadError}
        />
      )}
    </div>
  );
}
