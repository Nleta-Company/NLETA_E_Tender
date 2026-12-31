import { useEffect, useRef, useState } from 'react';
import { FiDownload, FiFileText, FiPrinter, FiX } from 'react-icons/fi';
import {
  buildAttachmentFilename,
  getAttachmentExtension,
  isPdfAttachment,
} from '../utils/tenderDocuments';
import './BOQSheet.css';

export default function UploadedBOQModal({
  tender,
  attachment,
  loadBlob,
  onClose,
  onShowInteractive = null,
}) {
  const [blobUrl, setBlobUrl] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const frameRef = useRef(null);
  const objectUrlRef = useRef('');

  const isPdf = isPdfAttachment(attachment);
  const extension = getAttachmentExtension(attachment);
  const filename = buildAttachmentFilename(tender, attachment, extension || '.pdf');

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = '';
      setBlobUrl('');
    }
    loadBlob()
      .then((blob) => {
        if (!(blob instanceof Blob) || !blob.size) {
          throw new Error('Empty BOQ file.');
        }
        const url = URL.createObjectURL(blob);
        if (active) {
          objectUrlRef.current = url;
          setBlobUrl(url);
        } else {
          URL.revokeObjectURL(url);
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError?.response?.data?.detail || 'Could not load the uploaded BOQ file.');
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = '';
      }
    };
  }, [loadBlob]);

  function printPdf() {
    const frameWindow = frameRef.current?.contentWindow;
    if (!frameWindow) return;
    frameWindow.focus();
    frameWindow.print();
  }

  return (
    <div
      className="boq-sheet-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className="boq-sheet-window boq-sheet-window--modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="uploaded-boq-title"
      >
        <header className="boq-sheet-toolbar">
          <div>
            <span>Uploaded BOQ · {attachment?.category || 'BOQ'}</span>
            <strong id="uploaded-boq-title">
              {tender?.tender_reference ? `${tender.tender_reference} — ` : ''}
              {attachment?.title || 'Bill of Quantities (BOQ)'}
            </strong>
          </div>
          <div className="boq-sheet-toolbar-actions">
            {blobUrl && (
              <a href={blobUrl} download={filename}>
                <FiDownload aria-hidden="true" /> Download BOQ
              </a>
            )}
            {blobUrl && isPdf && (
              <button type="button" onClick={printPdf}>
                <FiPrinter aria-hidden="true" /> Print
              </button>
            )}
            {onShowInteractive && (
              <button type="button" onClick={onShowInteractive}>
                Interactive BOQ Sheet
              </button>
            )}
            <button type="button" className="boq-sheet-close" onClick={onClose} aria-label="Close BOQ">
              <FiX />
            </button>
          </div>
        </header>
        <div className="boq-sheet-notices">
          {error && <p className="boq-sheet-error" role="alert">{error}</p>}
        </div>
        <div className="boq-uploaded-body">
          {loading ? (
            <div className="boq-sheet-unavailable">Loading uploaded BOQ document…</div>
          ) : error ? (
            <div className="boq-sheet-unavailable">{error}</div>
          ) : isPdf ? (
            <iframe
              ref={frameRef}
              className="boq-uploaded-frame"
              src={blobUrl}
              title={attachment?.title || 'Uploaded BOQ PDF'}
            />
          ) : (
            <div className="boq-uploaded-card">
              <FiFileText aria-hidden="true" />
              <strong>{attachment?.title || 'Bill of Quantities (BOQ)'}</strong>
              <span>Uploaded workbook format: {(extension || 'file').toUpperCase()}</span>
              {attachment?.uploaded_at && (
                <span>Uploaded {new Date(attachment.uploaded_at).toLocaleDateString('en-IN')}</span>
              )}
              {blobUrl && (
                <a className="boq-uploaded-download-btn" href={blobUrl} download={filename}>
                  <FiDownload aria-hidden="true" /> Download {filename}
                </a>
              )}
            </div>
          )}
        </div>
        <footer className="boq-sheet-footer">
          <span className="boq-sheet-tab" aria-current="page">{attachment?.category || 'BOQ'}</span>
          <span>Source: uploaded during tender creation.</span>
        </footer>
      </section>
    </div>
  );
}
