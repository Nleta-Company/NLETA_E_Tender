import { FiAlertCircle, FiCheckCircle, FiClock, FiFileText, FiX } from 'react-icons/fi';

const statusLabels = {
  missing: 'Missing',
  verification_pending: 'Uploaded – Verification Pending',
  verified: 'Verified',
  rejected: 'Rejected',
};

export default function MandatoryDocumentsModal({ requiredDocuments = [], onClose, onUploadNow }) {
  return (
    <div className="organisation-dialog-backdrop organisation-document-modal-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <section
        className="organisation-dialog organisation-document-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="mandatory-documents-title"
      >
        <button type="button" className="organisation-dialog-close" onClick={onClose} aria-label="Close document requirements">
          <FiX />
        </button>
        <span className="organisation-dialog-tag">Organisation requirements</span>
        <h2 id="mandatory-documents-title">Supporting documents required</h2>
        <p>Upload all required documents before completing your profile or creating a tender. Profile details can still be saved as a draft.</p>
        <div className="organisation-required-documents">
          {requiredDocuments.map((item) => {
            const missing = !item.is_complete;
            const rejected = item.status === 'rejected';
            const Icon = missing ? FiAlertCircle : item.status === 'verified' ? FiCheckCircle : FiClock;
            return (
              <div className={`organisation-required-document${missing ? ' is-missing' : ''}`} key={item.document_type}>
                <FiFileText />
                <div>
                  <strong>{item.title}</strong>
                  <span>{item.is_exempt ? 'GSTIN Not Applicable declaration' : item.file_name || 'No file uploaded'}</span>
                  {rejected && item.rejection_reason && <small>Admin reason: {item.rejection_reason}</small>}
                </div>
                <span className={`organisation-document-status status-${item.status || 'missing'}`}>
                  <Icon /> {statusLabels[item.status] || 'Missing'}
                </span>
              </div>
            );
          })}
        </div>
        <div className="organisation-document-modal-actions">
          <button type="button" className="organisation-secondary-action" onClick={onClose}>Close</button>
          <button type="button" className="organisation-primary-action" onClick={onUploadNow}>Upload Now</button>
        </div>
      </section>
    </div>
  );
}
