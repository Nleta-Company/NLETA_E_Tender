import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { FiStar } from 'react-icons/fi';
import { investorPost } from '../services/investorApi';
import { findBoqAttachment } from '../../shared/utils/tenderDocuments';

function tenderDeadline(value) {
  if (!value) return 'Not set';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Not available'
    : date.toLocaleString('en-IN', {
      dateStyle: 'medium',
      timeStyle: 'short',
      timeZone: 'Asia/Kolkata',
    });
}

function formatOpeningTime(value) {
  if (!value) return 'Not set';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Not available'
    : date.toLocaleString('en-IN', {
      dateStyle: 'medium',
      timeStyle: 'short',
      timeZone: 'Asia/Kolkata',
    });
}

export default function InvestorTenderCard({ tender }) {
  const navigate = useNavigate();
  const [isSaved, setIsSaved] = useState(Boolean(tender.is_saved));
  const [showRegistrationConfirm, setShowRegistrationConfirm] = useState(false);
  const [registrationPaymentStatus, setRegistrationPaymentStatus] = useState(
    tender.registration_payment_status || '',
  );
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const detailsUrl = `/investor/tenders/${tender.id}`;

  async function saveTender() {
    if (isSaved || busy) return;
    setBusy(true);
    setMessage('');
    try {
      await investorPost(`/investor/saved-tenders/${tender.id}/`, {});
      setIsSaved(true);
      setMessage('Tender saved.');
    } catch (error) {
      setMessage(error.response?.data?.detail || 'Could not save this tender.');
    } finally {
      setBusy(false);
    }
  }

  async function registerForTender() {
    if (busy) return;
    setBusy(true);
    setMessage('');
    try {
      const registration = await investorPost(`/investor/tenders/${tender.id}/register/`, {});
      setRegistrationPaymentStatus(registration.payment_status || 'payment_pending');
      setShowRegistrationConfirm(false);
      navigate(`/investor/tenders/${tender.id}/registration-payment`);
    } catch (error) {
      setMessage(error.response?.data?.detail || 'Could not register for this tender.');
    } finally {
      setBusy(false);
    }
  }

  const paymentUrl = `${detailsUrl}/registration-payment`;
  const isPaymentApproved = tender.is_registered || registrationPaymentStatus === 'approved';
  const hasRegistrationRequest = Boolean(registrationPaymentStatus);
  const registrationActionLabel = registrationPaymentStatus === 'verification_pending'
    ? 'Payment Under Review'
    : registrationPaymentStatus === 'rejected' || registrationPaymentStatus === 'resubmission_required'
      ? 'Fix Payment'
      : 'Payment Pending';

  return (
    <article className="investor-tender-card">
      <div className="investor-tender-card-heading">
        <span>{tender.tender_reference}</span>
        <button
          type="button"
          className={`investor-tender-save ${isSaved ? 'investor-tender-save--saved' : ''}`}
          aria-label={isSaved ? 'Tender saved' : 'Save tender'}
          title={isSaved ? 'Tender saved' : 'Save tender'}
          disabled={busy || isSaved}
          onClick={saveTender}
        >
          <FiStar aria-hidden="true" />
        </button>
      </div>
      <h2>{tender.tender_title}</h2>
      <p>{tender.organisation_name}</p>
      {isPaymentApproved && (
        <span className="investor-payment-complete-badge">Payment Complete</span>
      )}
      <dl>
        <dt>Category</dt><dd>{tender.work_category || 'Not specified'}</dd>
        <dt>Location</dt><dd>{tender.project_location || 'Not specified'}</dd>
        <dt>Registration deadline</dt><dd>{formatOpeningTime(tender.bid_submission_start)}</dd>
        <dt>Bid submission deadline</dt><dd>{tenderDeadline(tender.bid_submission_deadline)}</dd>
      </dl>
      <div className={`investor-tender-card-actions ${tender.phase === 'result' || tender.phase === 'result_pending' ? 'investor-tender-card-actions--single' : ''}`}>
        {(tender.phase === 'upcoming' || tender.phase === 'open') && (
          <>
            <Link className="investor-secondary-action" to={`${detailsUrl}/document`}>Document</Link>
          </>
        )}
        {(findBoqAttachment(tender.attachments || []) || tender.boq) && (
          <Link className="investor-secondary-action" to={`${detailsUrl}#boq`}>BOQ</Link>
        )}
        {tender.phase === 'upcoming' && (
          isPaymentApproved
            ? <button
              type="button"
              className="investor-primary-action"
              disabled
              title={`Applications open ${formatOpeningTime(tender.bid_submission_start)}`}
            >
              Apply
            </button>
            : hasRegistrationRequest
              ? <Link className="investor-primary-action" to={paymentUrl}>{registrationActionLabel}</Link>
              : <button
                type="button"
                className="investor-primary-action"
                disabled={busy}
                onClick={() => setShowRegistrationConfirm(true)}
              >
                Register
              </button>
        )}
        {tender.phase === 'open' && (
          tender.has_applied
            ? <Link className="investor-primary-action" to="/investor/applications">Applied</Link>
            : isPaymentApproved
            ? <Link className="investor-primary-action" to={`${detailsUrl}/apply`}>
              {tender.has_application_draft ? 'Continue Application' : 'Apply'}
            </Link>
              : hasRegistrationRequest
                ? <Link className="investor-primary-action" to={paymentUrl}>{registrationActionLabel}</Link>
                : <button type="button" className="investor-primary-action" disabled title="Registration closed when the tender opened">Registration Closed</button>
        )}
        {tender.phase === 'result_pending' && (
          <button type="button" className="investor-secondary-action" disabled>Result Coming Soon</button>
        )}
        {tender.phase === 'result' && (
          <Link className="investor-primary-action" to={`${detailsUrl}#result`}>Result</Link>
        )}
      </div>
      {message && <p className="investor-tender-card-message" role="status">{message}</p>}
      {showRegistrationConfirm && (
        <div className="investor-registration-confirm-backdrop" onClick={() => !busy && setShowRegistrationConfirm(false)}>
          <section
            className="investor-registration-confirm"
            role="dialog"
            aria-modal="true"
            aria-labelledby={`register-confirm-${tender.id}`}
            onClick={(event) => event.stopPropagation()}
          >
            <h3 id={`register-confirm-${tender.id}`}>Confirm tender registration request</h3>
            <p><strong>{tender.tender_reference}</strong> — {tender.tender_title}</p>
            <dl>
              <dt>Registration deadline</dt><dd>{formatOpeningTime(tender.bid_submission_start)}</dd>
              <dt>Next step</dt><dd>Your registration fee is calculated from this tender's estimated value and shown on the next page. Registration is confirmed after Admin approves your payment.</dd>
            </dl>
            <div className="investor-registration-confirm-actions">
              <button type="button" className="investor-secondary-action" disabled={busy} onClick={() => setShowRegistrationConfirm(false)}>Cancel</button>
              <button type="button" className="investor-primary-action" disabled={busy} onClick={registerForTender}>
                {busy ? 'Sending request…' : 'Confirm & continue'}
              </button>
            </div>
          </section>
        </div>
      )}
    </article>
  );
}
