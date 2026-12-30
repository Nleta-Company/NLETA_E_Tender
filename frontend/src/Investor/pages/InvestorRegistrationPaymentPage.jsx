import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { FiArrowLeft, FiCheckCircle, FiClock, FiUpload } from 'react-icons/fi';
import { investorGet, investorUpload } from '../services/investorApi';
import { apiFileUrl } from '../../config/env';
import CopyableValue from '../../shared/components/CopyableValue';

const PAYMENT_METHOD_LABELS = {
  upi: 'UPI',
  neft: 'NEFT',
  bank_transfer: 'Bank transfer',
  cheque: 'Cheque',
  other: 'Other',
};

const PAYMENT_BENEFICIARY_NAME = 'National Lift Escalator Testing Agency';

const PAYMENT_STATUS_LABELS = {
  payment_pending: 'Payment Pending',
  verification_pending: 'Payment Under Review',
  approved: 'Payment Complete',
  rejected: 'Payment Rejected',
  resubmission_required: 'Correction Required',
};

function formatOpeningTime(value) {
  if (!value) return 'Not set';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Not available'
    : date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

export default function InvestorRegistrationPaymentPage() {
  const { tenderId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const backTo = location.state?.returnTo || '/investor/payments';
  const backState = location.state?.parentReturnTo
    ? { returnTo: location.state.parentReturnTo }
    : undefined;
  const backLabel = backTo === '/investor/applications'
    ? 'My Applications'
    : backTo.endsWith('/apply')
      ? 'Application'
      : 'Tenders';
  const [data, setData] = useState(null);
  const [paymentMethod, setPaymentMethod] = useState('');
  const [utrReference, setUtrReference] = useState('');
  const [paymentDate, setPaymentDate] = useState('');
  const [paidAmount, setPaidAmount] = useState('');
  const [paymentScreenshot, setPaymentScreenshot] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [qrError, setQrError] = useState('');
  const [isRefreshingQr, setIsRefreshingQr] = useState(false);
  const qrRefreshAttempts = useRef(0);

  async function loadPayment() {
    setLoading(true);
    setError('');
    try {
      const result = await investorGet(`/investor/tenders/${tenderId}/registration-payment/`);
      setData(result);
      setPaymentMethod((current) => current || result.payment?.payment_method || result.payment_configuration?.enabled_methods?.[0] || '');
      setUtrReference(result.payment?.utr_reference || '');
      setPaymentDate(result.payment?.payment_date || '');
      setPaidAmount(result.fee_amount || '');
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not load registration payment details.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadPayment(); }, [tenderId]);

  async function refreshPaymentQr() {
    setQrError('');
    setIsRefreshingQr(true);
    try {
      const result = await investorGet(`/investor/tenders/${tenderId}/registration-payment/`);
      setData(result);
      if (!result.payment_configuration?.upi_qr_url) {
        setQrError(result.payment_configuration?.upi_qr_error || 'UPI QR is unavailable. Use the UPI ID above.');
      }
    } catch (requestError) {
      setQrError(requestError.response?.data?.detail || 'Could not refresh the UPI QR. Use the UPI ID above.');
    } finally {
      setIsRefreshingQr(false);
    }
  }

  function handleQrError() {
    if (qrRefreshAttempts.current >= 1) {
      setQrError('UPI QR could not be loaded. Use the UPI ID above or contact Admin.');
      return;
    }
    qrRefreshAttempts.current += 1;
    refreshPaymentQr();
  }

  useEffect(() => {
    qrRefreshAttempts.current = 0;
    setQrError('');
  }, [tenderId]);

  async function submitProof(event) {
    event.preventDefault();
    if (!data?.fee_assigned) return;
    if (!paymentMethod || !utrReference.trim() || !paymentDate || !paidAmount || !paymentScreenshot) {
      setError('Complete the payment details and attach the payment screenshot.');
      return;
    }
    if (Number(paidAmount) !== Number(data.fee_amount)) {
      setError(`Enter the exact registration fee of ₹${data.fee_amount}.`);
      return;
    }
    setBusy(true);
    setError('');
    setMessage('');
    const form = new FormData();
    form.append('payment_method', paymentMethod);
    form.append('utr_reference', utrReference.trim());
    form.append('payment_date', paymentDate);
    form.append('paid_amount', paidAmount);
    form.append('payment_screenshot', paymentScreenshot);
    if (receipt) form.append('receipt', receipt);
    try {
      const result = await investorUpload(`/investor/tenders/${tenderId}/registration-payment/`, form);
      setMessage(result.detail || 'Payment proof submitted for Admin verification.');
      setPaymentScreenshot(null);
      setReceipt(null);
      await loadPayment();
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not submit payment proof.');
    } finally {
      setBusy(false);
    }
  }

  const payment = data?.payment || {};
  const configuration = data?.payment_configuration || {};
  const status = data?.payment_status || '';
  const canSubmit = data?.fee_assigned
    && ['payment_pending', 'rejected', 'resubmission_required'].includes(status);
  const bankDetails = [
    ['Account holder', PAYMENT_BENEFICIARY_NAME],
    ['Bank', configuration.bank_name],
    ['Branch', configuration.bank_branch],
    ['Account number', configuration.bank_account_number],
    ['IFSC', configuration.bank_ifsc],
    ['MICR', configuration.bank_micr],
  ].filter(([, value]) => typeof value === 'string' && value.trim());

  return (
    <div className="investor-page investor-registration-payment-page">
      <div className="investor-page-heading">
        <div>
          <nav className="investor-breadcrumb" aria-label="Breadcrumb">
          <Link to="/investor">Investor Workspace</Link><b>/</b><Link to={backTo} state={backState}>{backLabel}</Link><b>/</b><strong>Registration Payment</strong>
          </nav>
          <h1>Tender Registration Payment</h1>
          <p>Registration is confirmed only after Admin verifies your payment.</p>
        </div>
        <button type="button" className="investor-secondary-action" onClick={() => navigate(backTo, { state: backState })}>
          <FiArrowLeft aria-hidden="true" /> Back to {backLabel}
        </button>
      </div>
      {loading && <div className="investor-state">Loading registration payment…</div>}
      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      {message && <div className="investor-state" role="status">{message}</div>}
      {!loading && data && (
        <>
          <section className="investor-panel investor-registration-payment-summary">
            <header><h2>{data.tender.tender_reference} — {data.tender.tender_title}</h2></header>
            <div className="investor-detail-grid">
              <div><span>Registration deadline</span><strong>{formatOpeningTime(data.tender.opening_time)}</strong></div>
              <div><span>Registration fee</span><strong>{data.fee_assigned ? `₹${data.fee_amount}` : 'Not available'}</strong></div>
              <div><span>Payment status</span><strong className={`investor-registration-status investor-registration-status--${status}`}>{PAYMENT_STATUS_LABELS[status] || status}</strong></div>
              <div><span>Registration status</span><strong>{status === 'approved' ? 'Registered' : 'Not confirmed yet'}</strong></div>
            </div>
          </section>

          {!data.fee_assigned && status !== 'approved' && (
            <section className="investor-panel investor-registration-payment-wait">
              <FiClock aria-hidden="true" />
              <div>
                <h2>Registration fee unavailable</h2>
                <p>The fee could not be calculated from the tender's saved estimated value. Contact NLETA before making a payment.</p>
              </div>
            </section>
          )}

          {status === 'verification_pending' && (
            <section className="investor-panel investor-registration-payment-wait">
              <FiClock aria-hidden="true" />
              <div>
                <h2>Payment proof submitted</h2>
                <p>Your payment is awaiting Admin verification. Registration will show as confirmed after approval.</p>
                {payment.has_screenshot && (
                  <a href={apiFileUrl(`/api/investor/registration-payments/${data.registration_id}/file/?field=payment_screenshot`)} target="_blank" rel="noreferrer">View submitted screenshot</a>
                )}
              </div>
            </section>
          )}

          {status === 'approved' && (
            <section className="investor-panel investor-registration-approved">
              <FiCheckCircle aria-hidden="true" />
              <div><h2>Registration confirmed</h2><p>Admin approved your payment. Your tender card now shows Registered.</p></div>
            </section>
          )}

          {status === 'rejected' && (
            <section className="investor-state investor-state--error">
              Payment rejected: {payment.remarks || 'Contact Admin for next steps.'}
            </section>
          )}
          {status === 'resubmission_required' && (
            <section className="investor-state investor-state--error">
              Correction requested: {payment.remarks || 'Please resubmit your payment proof.'}
            </section>
          )}

          {canSubmit && (
            <div className="investor-registration-payment-layout">
              <section className="investor-panel investor-registration-instructions-panel">
                <header><h2>Tender Payment</h2></header>
                <div className="investor-registration-charge-box">
                  <span>Registration fee</span>
                  <strong>₹{data.fee_amount}</strong>
                  <small>Pay this exact amount for your tender registration.</small>
                </div>
                <div className="investor-registration-instructions">
                  <strong>Payment instructions</strong>
                  <ol>
                    <li>Pay the registration fee shown above.</li>
                    <li>Enter the transaction reference and payment date.</li>
                    <li>Attach proof for Admin verification. Registration is confirmed after approval.</li>
                  </ol>
                </div>
                {paymentMethod === 'upi' && configuration.enabled_methods?.includes('upi') && (
                  <div className="investor-registration-upi-details">
                    <h3>UPI payment instructions</h3>
                    {configuration.upi_id
                      ? <CopyableValue label="UPI ID" value={configuration.upi_id} />
                      : <p>UPI ID is not configured.</p>}
                    {configuration.upi_qr_url ? (
                      <img
                        src={configuration.upi_qr_url}
                        alt="Admin payment UPI QR code"
                        onLoad={() => { qrRefreshAttempts.current = 0; setQrError(''); }}
                        onError={handleQrError}
                      />
                    ) : (
                      <p>QR code is not available. Use the UPI ID above.</p>
                    )}
                    {isRefreshingQr && <small role="status">Refreshing QR code…</small>}
                    {(qrError || configuration.upi_qr_error) && (
                      <div className="investor-registration-qr-error" role="status">
                        <span>{qrError || configuration.upi_qr_error}</span>
                        <button type="button" className="investor-secondary-action" onClick={() => { qrRefreshAttempts.current = 0; refreshPaymentQr(); }} disabled={isRefreshingQr}>
                          Refresh QR
                        </button>
                      </div>
                    )}
                  </div>
                )}
                {['neft', 'bank_transfer'].includes(paymentMethod) && configuration.enabled_methods?.some((method) => ['neft', 'bank_transfer'].includes(method)) && (
                  <div className="investor-registration-bank-details">
                    <h3>NEFT / Bank transfer details</h3>
                    {bankDetails.length
                      ? bankDetails.map(([label, value]) => <CopyableValue key={label} label={label} value={value} />)
                      : <p>Bank details are not configured yet.</p>}
                  </div>
                )}
                {paymentMethod === 'cheque' && configuration.enabled_methods?.includes('cheque') && (
                  <div className="investor-registration-bank-details">
                    <h3>Cheque payment details</h3>
                    <CopyableValue label="Cheque payable to" value={PAYMENT_BENEFICIARY_NAME} />
                  </div>
                )}
                {!configuration.enabled_methods?.length && (
                  <div className="investor-state investor-state--error">Admin has not enabled a payment method yet. Please check again later.</div>
                )}
              </section>
              <section className="investor-panel investor-registration-proof-panel">
                <header><h2>Payment Proof Submission</h2></header>
                <form className="investor-registration-payment-form" onSubmit={submitProof}>
                <label className="investor-field">
                  <span>Payment method</span>
                  <select value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value)} required>
                    {(configuration.enabled_methods || []).map((method) => (
                      <option key={method} value={method}>{PAYMENT_METHOD_LABELS[method] || method}</option>
                    ))}
                  </select>
                </label>
                <label className="investor-field">
                  <span>Transaction reference / UTR</span>
                  <input value={utrReference} onChange={(event) => setUtrReference(event.target.value)} required />
                </label>
                <label className="investor-field">
                  <span>Payment date</span>
                  <input type="date" value={paymentDate} onChange={(event) => setPaymentDate(event.target.value)} required />
                </label>
                <label className="investor-field">
                  <span>Amount paid (₹)</span>
                  <input type="number" min="0.01" step="0.01" value={paidAmount} onChange={(event) => setPaidAmount(event.target.value)} required />
                  <small>Must match the registration fee of ₹{data.fee_amount}.</small>
                </label>
                <label className="investor-field investor-field--wide">
                  <span>Payment screenshot / proof</span>
                  <input type="file" accept=".png,.jpg,.jpeg,.webp,.pdf" onChange={(event) => setPaymentScreenshot(event.target.files?.[0] || null)} required />
                  {paymentScreenshot && <small>Selected: {paymentScreenshot.name}</small>}
                </label>
                <label className="investor-field investor-field--wide">
                  <span>Receipt (optional)</span>
                  <input type="file" accept=".png,.jpg,.jpeg,.webp,.pdf" onChange={(event) => setReceipt(event.target.files?.[0] || null)} />
                  {receipt && <small>Selected: {receipt.name}</small>}
                </label>
                <div className="investor-registration-payment-actions">
                  <button type="button" className="investor-secondary-action" onClick={() => navigate('/investor/payments')}>Cancel</button>
                  <button type="submit" className="investor-primary-action" disabled={busy || !configuration.enabled_methods?.length}>
                    <FiUpload aria-hidden="true" /> {busy ? 'Submitting proof…' : 'Submit payment proof'}
                  </button>
                </div>
                </form>
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
