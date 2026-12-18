import { useEffect, useMemo, useState } from 'react';
import { FiDownload, FiEye } from 'react-icons/fi';
import { adminFileUrl, adminGet, adminPost } from '../../services/adminApi';

const STATUS_LABELS = {
  payment_pending: 'Payment Pending',
  verification_pending: 'Verification Pending',
  approved: 'Registered',
  rejected: 'Rejected',
  resubmission_required: 'Correction Required',
};

function formatCurrency(value) {
  if (value == null || value === '') return 'Not assigned';
  return `₹${Number(value).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

export default function InvestorRegistrationPaymentsSection() {
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState('');
  const [remarks, setRemarks] = useState({});
  const [busyId, setBusyId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [proof, setProof] = useState(null);

  async function loadRows() {
    setLoading(true);
    setError('');
    try {
      const result = await adminGet('/admin/investor-registration-payments/');
      setRows(Array.isArray(result) ? result : result.results || []);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not load Investor registration payments.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadRows(); }, []);

  const visibleRows = useMemo(() => {
    const term = search.trim().toLowerCase();
    return rows.filter((row) => {
      const matchesSearch = !term || [
        row.investor_name,
        row.investor_email,
        row.tender_reference,
        row.tender_title,
      ].some((value) => String(value || '').toLowerCase().includes(term));
      return matchesSearch && Boolean(row.payment_submitted_at);
    });
  }, [rows, search]);

  async function reviewPayment(row, action) {
    const reason = String(remarks[row.id] || '').trim();
    if (action !== 'approve' && !reason) {
      setError('Enter a reason before rejecting or requesting correction.');
      return;
    }
    setBusyId(row.id);
    setError('');
    setMessage('');
    try {
      await adminPost(`/admin/investor-registration-payments/${row.id}/action/`, {
        action,
        remarks: reason,
      });
      setMessage(action === 'approve'
        ? `Payment approved. ${row.investor_name} is now registered for ${row.tender_reference}.`
        : action === 'reject'
          ? 'Payment rejected with the stated reason.'
          : 'Correction request sent to the Investor.');
      await loadRows();
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not update registration payment.');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="admin-panel admin-investor-registration-payments">
      <header className="admin-investor-registration-heading">
        <div>
          <h2>Investor Tender Registration Payments</h2>
          <p>Investor registration fees are calculated automatically. This queue is for submitted payment proofs.</p>
        </div>
        <button type="button" onClick={loadRows} disabled={loading}>Refresh</button>
      </header>
      <label className="admin-investor-payment-search">
        <span>Search registration requests</span>
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Investor name/email or tender reference/title"
        />
      </label>
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {message && <div className="admin-state" role="status">{message}</div>}
      {loading ? <div className="admin-empty">Loading Investor registration requests…</div> : !visibleRows.length ? (
        <div className="admin-empty">No Investor payment proofs awaiting review.</div>
      ) : (
        <div className="admin-payment-list">
          {visibleRows.map((row) => {
            const canReview = row.payment_status === 'verification_pending';
            const proofUrl = row.payment_screenshot_url ? adminFileUrl(row.payment_screenshot_url) : '';
            const proofDownload = row.payment_screenshot_download_url
              ? adminFileUrl(row.payment_screenshot_download_url)
              : '';
            return (
              <article className="admin-payment-card" key={row.id}>
                <header className="admin-payment-card-heading">
                  <div>
                    <span className="admin-payment-reference">{row.tender_reference}</span>
                    <small className="admin-payment-request-id">Registration request #{row.id}</small>
                    <h2>{row.tender_title}</h2>
                    <p>{row.investor_name}</p>
                    <p>{row.investor_email}</p>
                  </div>
                  <span className={`admin-payment-status admin-payment-status--${row.payment_status}`}>
                    {STATUS_LABELS[row.payment_status] || row.payment_status}
                  </span>
                </header>
                <div className="admin-payment-details">
                  <div><span>Investor fee</span><strong>{formatCurrency(row.fee_amount)}</strong></div>
                  <div><span>Registration requested</span><strong>{formatDate(row.registered_at)}</strong></div>
                  <div><span>Tender opens</span><strong>{formatDate(row.opening_time)}</strong></div>
                  <div><span>Amount submitted</span><strong>{formatCurrency(row.paid_amount)}</strong></div>
                </div>
                <div className="admin-payment-details">
                  <div><span>Transaction reference</span><strong>{row.utr_reference || '—'}</strong></div>
                  <div><span>Payment date</span><strong>{row.payment_date || '—'}</strong></div>
                  <div><span>Method</span><strong>{row.payment_method || '—'}</strong></div>
                  <div><span>Proof submitted</span><strong>{formatDate(row.payment_submitted_at)}</strong></div>
                </div>
                <div className="admin-payment-proof-row">
                  <div><strong>Payment proof</strong><span>{row.payment_remarks || 'No Investor note.'}</span></div>
                  <div className="admin-payment-proof-actions">
                    {proofUrl ? (
                      <>
                        <button type="button" onClick={() => setProof({ title: `${row.tender_reference} — ${row.investor_name}`, url: proofUrl, downloadUrl: proofDownload })}>
                          <FiEye aria-hidden="true" /> Preview
                        </button>
                        <a href={proofDownload}><FiDownload aria-hidden="true" /> Download</a>
                      </>
                    ) : <span>Proof not submitted</span>}
                    {row.receipt_url && <a href={adminFileUrl(row.receipt_download_url)}>Receipt</a>}
                  </div>
                </div>
                {row.payment_status === 'resubmission_required' && (
                  <p className="admin-payment-remarks">Correction requested: {row.payment_remarks}</p>
                )}
                {canReview && (
                  <>
                    <label className="admin-investor-review-reason">
                      <span>Review remarks / rejection reason</span>
                      <textarea
                        value={remarks[row.id] || ''}
                        onChange={(event) => setRemarks((current) => ({ ...current, [row.id]: event.target.value }))}
                        placeholder="Required for rejection or correction request"
                      />
                    </label>
                    <footer className="admin-payment-card-actions">
                      <button
                        type="button"
                        className="admin-payment-verify"
                        disabled={busyId === row.id || !row.payment_screenshot_url || Number(row.paid_amount) !== Number(row.fee_amount)}
                        onClick={() => reviewPayment(row, 'approve')}
                      >
                        Approve & Register
                      </button>
                      <button type="button" disabled={busyId === row.id || !String(remarks[row.id] || '').trim()} onClick={() => reviewPayment(row, 'resubmission')}>
                        Request correction
                      </button>
                      <button type="button" disabled={busyId === row.id || !String(remarks[row.id] || '').trim()} onClick={() => reviewPayment(row, 'reject')}>
                        Reject
                      </button>
                    </footer>
                  </>
                )}
              </article>
            );
          })}
        </div>
      )}
      {proof && (
        <div className="admin-payment-preview-backdrop" onClick={() => setProof(null)}>
          <section className="admin-payment-preview" role="dialog" aria-modal="true" onClick={(event) => event.stopPropagation()}>
            <header><div><h2>Registration payment proof</h2><p>{proof.title}</p></div><a href={proof.downloadUrl}>Download</a><button type="button" onClick={() => setProof(null)}>Close</button></header>
            <iframe src={proof.url} title={proof.title} />
          </section>
        </div>
      )}
    </section>
  );
}
