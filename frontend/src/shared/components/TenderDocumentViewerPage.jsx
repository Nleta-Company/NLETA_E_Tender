import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { FiArrowLeft, FiDownload, FiPrinter } from 'react-icons/fi';
import './TenderDocumentViewerPage.css';

export default function TenderDocumentViewerPage({ loadDocument, backTo, backState, filename, title = 'Tender Document' }) {
  const [documentUrl, setDocumentUrl] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const frameRef = useRef(null);
  const objectUrlRef = useRef('');

  useEffect(() => {
    let active = true;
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
  }, [loadDocument]);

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
          <span>NLETA E-Tender</span>
          <h1>{title}</h1>
        </div>
        <nav aria-label="Tender document actions">
          <Link className="tender-document-action tender-document-action--secondary" to={backTo} state={backState}>
            <FiArrowLeft aria-hidden="true" /> Back
          </Link>
          {documentUrl && (
            <>
              <a className="tender-document-action tender-document-action--secondary" href={documentUrl} download={filename}>
                <FiDownload aria-hidden="true" /> Download PDF
              </a>
              <button className="tender-document-action tender-document-action--primary" type="button" onClick={printDocument}>
                <FiPrinter aria-hidden="true" /> Print
              </button>
            </>
          )}
        </nav>
      </header>
      {isLoading ? (
        <div className="tender-document-state" role="status">Preparing tender document…</div>
      ) : error ? (
        <div className="tender-document-state tender-document-state--error" role="alert">{error}</div>
      ) : (
        <iframe ref={frameRef} className="tender-document-frame" src={documentUrl} title={`${title} PDF preview`} />
      )}
    </div>
  );
}
