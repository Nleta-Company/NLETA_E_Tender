import { useEffect, useState } from 'react';
import { FiDownload, FiEye, FiX } from 'react-icons/fi';
import { adminFileUrl, adminGet, adminPatch, adminPost } from '../../services/adminApi';
import PaymentSettingsSection from './PaymentSettingsSection';
import TenderFeeSettingsSection from './TenderFeeSettingsSection';
import InvestorRegistrationPaymentsSection from './InvestorRegistrationPaymentsSection';

const PAYMENT_STATUSES = [
  ['not_submitted', 'Payment Pending'],
  ['submitted', 'Submitted'],
  ['verification_pending', 'Verification Pending'],
  ['approved', 'Payment Complete'],
  ['rejected', 'Rejected'],
  ['resubmission_required', 'Resubmission Required'],
];

const STATUS_LABELS = Object.fromEntries(PAYMENT_STATUSES);

function formatCurrency(value) {
  if (value == null || value === '') return '—';
  const amount = Number(value);
  return Number.isFinite(amount)
    ? `₹${amount.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : '—';
}

function formatSubmittedAt(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

function formatPaymentMethod(value) {
  return value ? value.replaceAll('_', ' ') : '—';
}

export default function PaymentApprovalsPage() {
  const [payments, setPayments] = useState([]);
  const [activeSection, setActiveSection] = useState('verification');
  const [search, setSearch] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [remarks, setRemarks] = useState({});
  const [publicationFees, setPublicationFees] = useState({});
  const [busyPaymentId, setBusyPaymentId] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const [reasonEditor, setReasonEditor] = useState(null);
  const [selectedProof, setSelectedProof] = useState(null);
  const visiblePayments = activeSection === 'organisation_fees'
    ? payments.filter((payment) => payment.status === 'not_submitted')
    : payments;

  useEffect(() => {
    if (!['verification', 'organisation_fees'].includes(activeSection)) return undefined;
    let active = true;
    const params = new URLSearchParams();
    if (activeSection === 'verification' && statusFilter !== 'all') {
      params.set('status', statusFilter);
    }
    if (appliedSearch) params.set('search', appliedSearch);
    const query = params.toString();
    setIsLoading(true);
    setError('');
    adminGet(`/admin/payments/${query ? `?${query}` : ''}`)
      .then((data) => {
        if (active) setPayments(Array.isArray(data) ? data : data.results || []);
      })
      .catch((requestError) => {
        const status = requestError.response?.status;
        const detail = requestError.response?.data?.detail;
        if (active) {
          setError(detail || (status
            ? `Could not load tender payments (HTTP ${status}).`
            : 'Could not reach the payment service. Check the Django server and API URL.'));
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => { active = false; };
  }, [activeSection, appliedSearch, statusFilter, refreshKey]);

  useEffect(() => {
    if (!selectedProof) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') {
        setSelectedProof(null);
      }
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [selectedProof]);

  function showSection(section) {
    setActiveSection(section);
    setError('');
    setMessage('');
  }

  async function action(payment, actionName) {
    const reason = (remarks[payment.id] || '').trim();
    if (['reject', 'resubmission'].includes(actionName) && !reason) {
      setError('Enter a reason before rejecting a payment or requesting resubmission.');
      return;
    }
    setBusyPaymentId(payment.id);
    setError('');
    setMessage('');
    try {
      await adminPost(`/admin/payments/${payment.id}/action/`, {
        action: actionName,
        remarks: reason,
      }, actionName === 'approve' ? { timeout: 60000 } : undefined);
      setMessage(actionName === 'approve'
        ? 'Payment verified. This tender is now published and publicly visible.'
        : actionName === 'reject'
          ? 'Payment rejected with the stated reason.'
          : 'Resubmission requested with the stated reason.');
      setRemarks((current) => ({ ...current, [payment.id]: '' }));
      setReasonEditor(null);
      setRefreshKey((current) => current + 1);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || (
        requestError.response
          ? `Could not ${actionName} payment (HTTP ${requestError.response.status}).`
          : 'Could not confirm whether the payment action completed. Refresh the payment list before retrying.'
      ));
    } finally {
      setBusyPaymentId(null);
    }
  }

  async function assignPublicationFee(payment) {
    const amount = String(publicationFees[payment.id] ?? payment.fee_override_amount ?? '').trim();
    if (!/^\d+(?:\.\d{1,2})?$/.test(amount) || Number(amount) <= 0) {
      setError('Enter a publication fee greater than zero with up to two decimal places.');
      return;
    }
    setBusyPaymentId(payment.id);
    setError('');
    setMessage('');
    try {
      await adminPatch(`/admin/payments/${payment.id}/fee/`, { amount });
      setMessage(`Publication fee assigned to ${payment.organisation_name} for ${payment.tender_reference}.`);
      setPublicationFees((current) => ({ ...current, [payment.id]: '' }));
      setRefreshKey((current) => current + 1);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not assign the publication fee.');
    } finally {
      setBusyPaymentId(null);
    }
  }

  return (
    <div className="admin-page admin-payment-page">
      <div className="admin-page-heading">
        <div>
          <h1>Payment Management</h1>
          <p>Set Investor registration fee bands, assign Organisation publication fees and verify payment proofs.</p>
        </div>
      </div>
      <nav className="admin-tabs" aria-label="Payment management sections">
        <button
          type="button"
          className={activeSection === 'verification' ? 'active' : ''}
          aria-pressed={activeSection === 'verification'}
          onClick={() => showSection('verification')}
        >
          Payment Verification
        </button>
        <button
          type="button"
          className={activeSection === 'organisation_fees' ? 'active' : ''}
          aria-pressed={activeSection === 'organisation_fees'}
          onClick={() => showSection('organisation_fees')}
        >
          Organisation Fees
        </button>
        <button
          type="button"
          className={activeSection === 'fee' ? 'active' : ''}
          aria-pressed={activeSection === 'fee'}
          onClick={() => showSection('fee')}
        >
          Investor Fee Settings
        </button>
        <button
          type="button"
          className={activeSection === 'instruction' ? 'active' : ''}
          aria-pressed={activeSection === 'instruction'}
          onClick={() => showSection('instruction')}
        >
          Instruction
        </button>
        <button
          type="button"
          className={activeSection === 'investor_registration' ? 'active' : ''}
          aria-pressed={activeSection === 'investor_registration'}
          onClick={() => showSection('investor_registration')}
        >
          Investor Registration
        </button>
      </nav>
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {message && <div className="admin-state" role="status">{message}</div>}
      {activeSection === 'fee' ? <TenderFeeSettingsSection />
        : activeSection === 'instruction' ? <PaymentSettingsSection />
        : activeSection === 'investor_registration' ? <InvestorRegistrationPaymentsSection />
        : (
        <>
          {activeSection === 'organisation_fees' && (
            <section className="admin-panel" aria-label="Organisation publication fee assignments">
              <h2>Organisation publication fee assignments</h2>
              <p>Each submitted tender appears here for an individual fee. Assign or update the fee before payment proof is submitted; the Organisation can then pay from Payment &amp; Verification.</p>
            </section>
          )}
          <section className="admin-panel admin-payment-filter-panel">
            <form
              className="admin-payment-filters"
              onSubmit={(event) => {
                event.preventDefault();
                setAppliedSearch(search.trim());
              }}
            >
              <label className="admin-search">
                <input
                  aria-label="Search payments"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder={activeSection === 'organisation_fees'
                    ? 'Search tender reference, organisation or title'
                    : 'Search tender reference, organisation, title or UTR'}
                />
              </label>
              {activeSection === 'verification' && (
                <label className="admin-payment-status-filter">
                  <span>Status</span>
                  <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
                    <option value="all">All payment records</option>
                    {PAYMENT_STATUSES.map(([value, label]) => (
                      <option key={value} value={value}>{label}</option>
                    ))}
                  </select>
                </label>
              )}
              <button type="submit">Search</button>
            </form>
          </section>
            <section className="admin-payment-list" aria-label="Tender payments">
              {!isLoading && !visiblePayments.length && (
                <div className="admin-empty">
                  {activeSection === 'organisation_fees'
                    ? 'No Organisation publication fees are awaiting assignment.'
                    : 'No payments match this status or search.'}
                </div>
              )}
              {isLoading && <div className="admin-empty">Loading payments…</div>}
              {!isLoading && visiblePayments.map((payment) => {
              const canReview = ['submitted', 'verification_pending'].includes(payment.status);
              const reason = (remarks[payment.id] || '').trim();
              const expectedAmount = payment.approved_charge_amount ?? payment.charge_amount;
              const amountMatches = expectedAmount != null
                && Number(payment.paid_amount) === Number(expectedAmount);
              const proofComplete = Boolean(
                payment.payment_screenshot_url
                && payment.utr_reference
                && payment.payment_date
                && Number(payment.paid_amount) > 0
                && amountMatches,
              );
              const editingReason = reasonEditor?.paymentId === payment.id;
              const statusLabel = !payment.fee_assigned && payment.status === 'not_submitted'
                ? 'Publication fee assignment pending'
                : STATUS_LABELS[payment.status] || payment.status.replaceAll('_', ' ');
              return (
                <article className="admin-payment-card" key={payment.id}>
                  <header className="admin-payment-card-heading">
                    <div>
                      <span className="admin-payment-reference">{payment.tender_reference}</span>
                      <small className="admin-payment-request-id">Payment request #{payment.id}</small>
                      <h2>{payment.tender_title}</h2>
                      <p>{payment.organisation_name}</p>
                      <p>{payment.organisation_email}</p>
                    </div>
                    <span className={`admin-payment-status admin-payment-status--${payment.status}`}>
                      {statusLabel}
                    </span>
                  </header>
                  <div className="admin-payment-details">
                    <div className="admin-payment-amount">
                      <span>{payment.paid_amount != null ? 'Amount paid' : 'Publication fee'}</span>
                      <strong>{payment.paid_amount != null
                        ? formatCurrency(payment.paid_amount)
                        : payment.fee_assigned
                          ? formatCurrency(payment.charge_amount)
                          : 'Awaiting Admin assignment'}</strong>
                      {!amountMatches && payment.paid_amount != null && (
                        <small className="admin-payment-warning">
                          Expected {formatCurrency(expectedAmount)}
                        </small>
                      )}
                    </div>
                    <div>
                      <span>Transaction reference</span>
                      <strong>{payment.utr_reference || '—'}</strong>
                    </div>
                    <div>
                      <span>Payment date</span>
                      <strong>{payment.payment_date || '—'}</strong>
                    </div>
                    <div>
                      <span>Method</span>
                      <strong>{formatPaymentMethod(payment.payment_method)}</strong>
                    </div>
                  </div>
                  <div className="admin-payment-proof-row">
                    <div>
                      <strong>Payment proof</strong>
                      <span>Submitted {formatSubmittedAt(payment.submitted_at)}</span>
                    </div>
                    <div className="admin-payment-proof-actions">
                      {payment.payment_screenshot_url ? (
                        <>
                          <button
                            type="button"
                            onClick={() => setSelectedProof({
                              title: `Payment proof — ${payment.tender_reference}`,
                              url: adminFileUrl(payment.payment_screenshot_url),
                              downloadUrl: adminFileUrl(payment.payment_screenshot_download_url),
                            })}
                          >
                            <FiEye aria-hidden="true" /> Preview
                          </button>
                          <a href={adminFileUrl(payment.payment_screenshot_download_url)}>
                            <FiDownload aria-hidden="true" /> Download
                          </a>
                        </>
                      ) : <span>Not submitted</span>}
                      {payment.receipt_url && (
                        <a href={adminFileUrl(payment.receipt_download_url)}>Receipt</a>
                      )}
                    </div>
                  </div>
                  {payment.remarks && <p className="admin-payment-remarks">Organisation note: {payment.remarks}</p>}
                  {activeSection === 'organisation_fees' && payment.status === 'not_submitted' && (
                    <div className="admin-payment-fee-editor">
                      <label>
                        <span>Set this Organisation's publication fee (₹)</span>
                        <input
                          type="number"
                          min="0.01"
                          step="0.01"
                          value={publicationFees[payment.id] ?? payment.fee_override_amount ?? (
                            payment.fee_assigned ? payment.charge_amount : ''
                          )}
                          onChange={(event) => setPublicationFees((current) => ({
                            ...current,
                            [payment.id]: event.target.value,
                          }))}
                          disabled={busyPaymentId === payment.id}
                        />
                      </label>
                      <button
                        type="button"
                        disabled={busyPaymentId === payment.id}
                        onClick={() => assignPublicationFee(payment)}
                      >
                        {busyPaymentId === payment.id ? 'Sending…' : 'Assign fee and notify Organisation'}
                      </button>
                    </div>
                  )}
                  {editingReason && (
                    <div className="admin-payment-reason">
                      <label htmlFor={`payment-reason-${payment.id}`}>
                        {reasonEditor.actionName === 'reject' ? 'Reason for rejection' : 'What needs to be corrected?'}
                      </label>
                      <textarea
                        id={`payment-reason-${payment.id}`}
                        value={remarks[payment.id] || ''}
                        onChange={(event) => setRemarks((current) => ({
                          ...current,
                          [payment.id]: event.target.value,
                        }))}
                        autoFocus
                      />
                      <div>
                        <button
                          type="button"
                          className="admin-payment-confirm-reason"
                          disabled={!reason || busyPaymentId === payment.id}
                          onClick={() => action(payment, reasonEditor.actionName)}
                        >
                          {reasonEditor.actionName === 'reject' ? 'Confirm rejection' : 'Send request'}
                        </button>
                        <button type="button" onClick={() => setReasonEditor(null)}>Cancel</button>
                      </div>
                    </div>
                  )}
                  {canReview && (
                    <footer className="admin-payment-card-actions">
                      <button
                        type="button"
                        className="admin-payment-verify"
                        disabled={!proofComplete || busyPaymentId === payment.id}
                        title={!proofComplete ? 'A transaction reference, payment date, matching amount and proof are required.' : ''}
                        onClick={() => action(payment, 'approve')}
                      >
                        Verify payment
                      </button>
                      <button
                        type="button"
                        disabled={busyPaymentId === payment.id}
                        onClick={() => setReasonEditor({ paymentId: payment.id, actionName: 'reject' })}
                      >
                        Reject
                      </button>
                      <button
                        type="button"
                        disabled={busyPaymentId === payment.id}
                        onClick={() => setReasonEditor({ paymentId: payment.id, actionName: 'resubmission' })}
                      >
                        Request correction
                      </button>
                    </footer>
                  )}
                </article>
              );
              })}
            </section>
        </>
      )}
      {selectedProof && (
        <div
          className="admin-payment-preview-backdrop"
          onClick={() => setSelectedProof(null)}
        >
          <section
            className="admin-payment-preview"
            role="dialog"
            aria-modal="true"
            aria-labelledby="admin-payment-preview-title"
            onClick={(event) => event.stopPropagation()}
          >
            <header>
              <div>
                <h2 id="admin-payment-preview-title">Payment proof</h2>
                <p>{selectedProof.title}</p>
              </div>
              <a href={selectedProof.downloadUrl}>Download</a>
              <button
                type="button"
                aria-label="Close preview"
                onClick={() => setSelectedProof(null)}
              >
                <FiX aria-hidden="true" />
              </button>
            </header>
            <iframe src={selectedProof.url} title={selectedProof.title} />
          </section>
        </div>
      )}
    </div>
  );
}
