import { useCallback, useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { organisationDownload, organisationGet } from '../../shared/auth/organisationApi';
import TenderDocumentViewerPage from '../../shared/components/TenderDocumentViewerPage';
import {
  buildAttachmentFilename,
  getAttachmentExtension,
  isPdfAttachment,
  resolveRequestedAttachment,
} from '../../shared/utils/tenderDocuments';

export default function OrganisationTenderDocumentPage() {
  const { tenderId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const [tender, setTender] = useState(null);
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState('');

  const docParam = searchParams.get('doc') || '';
  const attachmentParam = searchParams.get('attachment') || '';

  useEffect(() => {
    let active = true;
    setLoadingList(true);
    setListError('');
    organisationGet(`/organisation/tenders/${tenderId}/`)
      .then((result) => {
        if (active) setTender(result);
      })
      .catch((error) => {
        if (active) setListError(error.response?.data?.detail || 'Could not load tender documents.');
      })
      .finally(() => {
        if (active) setLoadingList(false);
      });
    return () => { active = false; };
  }, [tenderId]);

  const attachments = tender?.attachments || [];
  const activeAttachment = resolveRequestedAttachment(attachments, docParam, attachmentParam);
  const activeAttachmentId = activeAttachment?.id || null;

  const loadDocument = useCallback(() => {
    if (activeAttachmentId) {
      return organisationDownload(
        `/organisation/tenders/${tenderId}/document/?attachment_id=${activeAttachmentId}`,
      );
    }
    return organisationDownload(`/organisation/tenders/${tenderId}/document/`);
  }, [tenderId, activeAttachmentId]);

  function handleSelectDocument(doc) {
    const next = new URLSearchParams(searchParams);
    next.set('attachment', String(doc.id));
    next.delete('doc');
    setSearchParams(next, { replace: true });
  }

  const title = activeAttachment?.title || tender?.tender_title || 'Tender Document';
  const subtitle = tender?.tender_reference ? `NLETA E-Tender · ${tender.tender_reference}` : 'NLETA E-Tender';
  const isPdf = activeAttachment ? isPdfAttachment(activeAttachment) : true;
  const fileExtension = activeAttachment ? (getAttachmentExtension(activeAttachment) || '.pdf') : '.pdf';
  const filename = activeAttachment
    ? buildAttachmentFilename(tender, activeAttachment, fileExtension)
    : `NLETA-Tender-${tenderId}.pdf`;

  return (
    <TenderDocumentViewerPage
      loadDocument={loadDocument}
      backTo="/organisation/tenders"
      filename={filename}
      title={title}
      subtitle={subtitle}
      documents={attachments}
      activeDocumentId={activeAttachmentId}
      onSelectDocument={handleSelectDocument}
      isPdf={isPdf}
      fileExtension={fileExtension}
      summaryTo={`/organisation/tenders/${tenderId}/print`}
      loadingList={loadingList}
      listError={listError}
    />
  );
}
