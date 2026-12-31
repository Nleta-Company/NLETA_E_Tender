import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { FiArrowLeft, FiDownload, FiFileText, FiPrinter } from 'react-icons/fi';
import './TenderDocumentViewerPage.css';

export default function TenderDocumentViewerPage({
  loadDocument,
  backTo,
  backState,
  filename,
  title = 'Tender Document',
  subtitle = 'NLETA E-Tender',
  documents = [],
  activeDocumentId = null,
  onSelectDocument = null,
  isPdf = true,
  fileExtension = '.pdf',
  summaryTo = '',
  loadingList = false,
  listError = '',
}) {
  const [documentUrl, setDocumentUrl] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const frameRef = useRef(null);
  const objectUrlRef = useRef('');

  useEffect(() => {
    let active = true;
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = '';
      setDocumentUrl('');
    }
    if (loadingList) {
      setIsLoading(true);
      setError('');
      return () => { active = false; };
    }
    setIsLoading(true);
    setError('');
    loadDocument()
      .then((blob) => {
        if (!(blob instanceof Blob) || !blob.size) {
          throw new Error('The tender document response was empty.');
        }
        const url = URL.createObjectURL(blob);
        if (active) {
          objectUrlRef.current = url;
          setDocumentUrl(url);
        } else {
          URL.revokeObjectURL(url);
        }
      })
      .catch(() => {
        if (active) setError('Could not load the tender document. Please try again.');
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = '';
      }
    };
  }, [loadDocument, loadingList]);

  function printDocument() {
    const frameWindow = frameRef.current?.contentWindow;
    if (!frameWindow) return;
    frameWindow.focus();
    frameWindow.print();
  }

  return (
    <div className="tender-document-viewer">
      <header className="tender-document-toolbar">
        <div>
          <span>{subtitle}</span>
          <h1>{title}</h1>
        </div>
        <nav aria-label="Tender document actions">
          <Link className="tender-document-action tender-document-action--secondary" to={backTo} state={backState}>
            <FiArrowLeft aria-hidden="true" /> Back
          </Link>
          {summaryTo && (
            <Link className="tender-document-action tender-document-action--secondary" to={summaryTo}>
              <FiFileText aria-hidden="true" /> Tender Summary
            </Link>
          )}
          {documentUrl && (
            <>
              <a className="tender-document-action tender-document-action--secondary" href={documentUrl} download={filename}>
                <FiDownload aria-hidden="true" /> {isPdf ? 'Download PDF' : 'Download File'}
              </a>
              {isPdf && (
                <button className="tender-document-action tender-document-action--primary" type="button" onClick={printDocument}>
                  <FiPrinter aria-hidden="true" /> Print
                </button>
              )}
            </>
          )}
        </nav>
      </header>
      {documents.length > 0 && onSelectDocument && (
        <div className="tender-document-tabs" role="tablist" aria-label="Uploaded tender documents">
          {documents.map((doc) => {
            const selected = String(doc.id) === String(activeDocumentId);
            return (
              <button
                key={doc.id}
                type="button"
                role="tab"
                aria-selected={selected}
                className={`tender-document-tab${selected ? ' is-active' : ''}`}
                onClick={() => onSelectDocument(doc)}
              >
                <FiFileText aria-hidden="true" />
                <span>{doc.title || doc.category}</span>
              </button>
            );
          })}
        </div>
      )}
      {listError ? (
        <div className="tender-document-state tender-document-state--error" role="alert">{listError}</div>
      ) : isLoading ? (
        <div className="tender-document-state" role="status">Preparing tender document…</div>
      ) : error ? (
        <div className="tender-document-state tender-document-state--error" role="alert">{error}</div>
      ) : isPdf ? (
        <iframe ref={frameRef} className="tender-document-frame" src={documentUrl} title={`${title} PDF preview`} />
      ) : (
        <div className="tender-document-nonpdf">
          <FiFileText aria-hidden="true" />
          <strong>{title}</strong>
          <span>Uploaded file format ({(fileExtension || 'file').toUpperCase()}) cannot be previewed inline in the browser.</span>
          {documentUrl && (
            <a className="tender-document-action" href={documentUrl} download={filename}>
              <FiDownload aria-hidden="true" /> Download {filename}
            </a>
          )}
        </div>
      )}
    </div>
  );
}
