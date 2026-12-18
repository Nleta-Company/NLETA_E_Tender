import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FiCheckCircle, FiClock, FiCreditCard, FiRefreshCw } from 'react-icons/fi';
import { investorGet } from '../services/investorApi';

const PAYMENT_STATUS_LABELS = {
  payment_pending: 'Payment Pending',
  verification_pending: 'Payment Under Review',
  approved: 'Payment Complete',
  rejected: 'Payment Rejected',
  resubmission_required: 'Correction Required',
};

function formatCurrency(value) {
  if (value == null || value === '') return 'Awaiting fee assignment';
  return `₹${Number(value).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function formatDate(value) {
  if (!value) return 'Not set';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Not available'
    : date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

function PaymentAction({ registration }) {
  const paymentUrl = `/investor/tenders/${registration.tender_id}/registration-payment`;
  if (registration.payment_status !== 'approved') {
    const label = registration.payment_status === 'verification_pending'
      ? 'View payment status'
      : registration.payment_status === 'rejected' || registration.payment_status === 'resubmission_required'
        ? 'Correct payment'
        : 'View payment';
    return <Link className="investor-primary-action" to={paymentUrl}>{label}</Link>;
  }
  if (registration.phase === 'upcoming') {
    return (
      <button
        type="button"
        className="investor-primary-action"
        disabled
        title={`Applications open ${formatDate(registration.opening_time)}`}
      >
        Apply when tender opens
      </button>
    );
  }
  if (registration.phase === 'open' && !registration.has_applied) {
    return <Link className="investor-primary-action" to={`/investor/tenders/${registration.tender_id}#application`}>Apply</Link>;
  }
  if (registration.has_applied) {
    return <Link className="investor-secondary-action" to="/investor/applications">Application submitted</Link>;
  }
  if (registration.phase === 'result' || registration.phase === 'result_pending') {
    return <Link className="investor-secondary-action" to={`/investor/tenders/${registration.tender_id}#result`}>View result</Link>;
  }
  return <button type="button" className="investor-secondary-action" disabled>Tender no longer active</button>;
}

export default function InvestorPaymentsPage() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const loadPayments = useCallback(async (isRefresh = false) => {
    setError('');
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      const result = await investorGet('/investor/registration-payments/');
      setRows(Array.isArray(result) ? result : result.results || []);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not load registration payments.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { loadPayments(); }, [loadPayments]);

  const pendingCount = rows.filter((row) => row.payment_status === 'payment_pending').length;
  const reviewCount = rows.filter((row) => row.payment_status === 'verification_pending').length;
  const completeCount = rows.filter((row) => row.payment_status === 'approved').length;

  return (
    <div className="investor-page investor-payments-page">
      <div className="investor-page-heading">
        <div>
          <nav className="investor-breadcrumb" aria-label="Breadcrumb">
            <Link to="/investor">Investor Workspace</Link><b>/</b><strong>Payments</strong>
          </nav>
          <h1>Tender Registration Payments</h1>
          <p>Track each tender fee, submitted proof, and Admin decision.</p>
        </div>
        <button type="button" className="investor-secondary-action" onClick={() => loadPayments(true)} disabled={refreshing}>
          <FiRefreshCw aria-hidden="true" /> {refreshing ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>
      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      <div className="investor-payment-summary">
        <article><FiClock aria-hidden="true" /><div><strong>{pendingCount}</strong><span>Payment Pending</span></div></article>
        <article><FiCreditCard aria-hidden="true" /><div><strong>{reviewCount}</strong><span>Under Review</span></div></article>
        <article><FiCheckCircle aria-hidden="true" /><div><strong>{completeCount}</strong><span>Payment Complete</span></div></article>
      </div>
      {loading ? <div className="investor-state">Loading registration payments…</div> : !rows.length ? (
        <div className="investor-empty investor-payments-empty">
          <FiCreditCard aria-hidden="true" />
          <strong>No tender registration payments yet</strong>
          <span>When you request registration for a tender, its fee and payment status will appear here.</span>
          <Link className="investor-primary-action" to="/investor/tenders">Browse Tenders</Link>
        </div>
      ) : (
        <div className="investor-registration-payment-list">
          {rows.map((registration) => (
            <article className="investor-registration-payment-card" key={registration.registration_id}>
              <header>
                <div>
                  <span>{registration.tender_reference}</span>
                  <h2>{registration.tender_title}</h2>
                  <p>{registration.organisation_name}</p>
                </div>
                <strong className={`investor-registration-status investor-registration-status--${registration.payment_status}`}>
                  {PAYMENT_STATUS_LABELS[registration.payment_status] || registration.payment_status}
                </strong>
              </header>
              <dl>
                <div><dt>Registration fee</dt><dd>{formatCurrency(registration.fee_amount)}</dd></div>
                <div><dt>Registration deadline</dt><dd>{formatDate(registration.opening_time)}</dd></div>
                <div><dt>Bid submission deadline</dt><dd>{formatDate(registration.deadline)}</dd></div>
                <div><dt>Payment submitted</dt><dd>{formatDate(registration.payment_submitted_at)}</dd></div>
              </dl>
              {registration.payment_remarks && (
                <p className={`investor-registration-payment-remarks${registration.payment_status === 'rejected' || registration.payment_status === 'resubmission_required' ? ' investor-registration-payment-remarks--error' : ''}`}>
                  {registration.payment_remarks}
                </p>
              )}
              <footer><PaymentAction registration={registration} /></footer>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
