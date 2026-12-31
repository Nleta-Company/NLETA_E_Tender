import { useCallback, useEffect, useState } from 'react';
import { useLocation, useParams, useSearchParams } from 'react-router-dom';
import { investorDownload, investorGet } from '../services/investorApi';
import TenderDocumentViewerPage from '../../shared/components/TenderDocumentViewerPage';
import {
  buildAttachmentFilename,
  getAttachmentExtension,
  isPdfAttachment,
  resolveRequestedAttachment,
} from '../../shared/utils/tenderDocuments';

export default function InvestorTenderDocumentPage() {
  const { tenderId } = useParams();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const [tenderData, setTenderData] = useState(null);
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState('');

  const docParam = searchParams.get('doc') || '';
  const attachmentParam = searchParams.get('attachment') || '';

  useEffect(() => {
    let active = true;
    setLoadingList(true);
    setListError('');
    investorGet(`/investor/tenders/${tenderId}/`)
      .then((result) => {
        if (active) setTenderData(result);
      })
      .catch((error) => {
        if (active) setListError(error.response?.data?.detail || 'Could not load tender documents.');
      })
      .finally(() => {
        if (active) setLoadingList(false);
      });
    return () => { active = false; };
  }, [tenderId]);

  const tender = tenderData?.tender;
  const attachments = tenderData?.attachments || [];
  const activeAttachment = resolveRequestedAttachment(attachments, docParam, attachmentParam);
  const activeAttachmentId = activeAttachment?.id || null;

  const loadDocument = useCallback(() => {
    if (activeAttachmentId) {
      return investorDownload(
        `/investor/tenders/${tenderId}/document/?attachment_id=${activeAttachmentId}`,
      );
    }
    return investorDownload(`/investor/tenders/${tenderId}/document/`);
  }, [tenderId, activeAttachmentId]);

  function handleSelectDocument(doc) {
    const next = new URLSearchParams(searchParams);
    next.set('attachment', String(doc.id));
    next.delete('doc');
    setSearchParams(next, { replace: true });
  }

  const tenderPath = `/investor/tenders/${tenderId}`;
  const backTo = location.state?.returnTo || tenderPath;
  const backState = backTo === tenderPath && location.state?.parentReturnTo
    ? { returnTo: location.state.parentReturnTo }
    : undefined;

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
      backTo={backTo}
      backState={backState}
      filename={filename}
      title={title}
      subtitle={subtitle}
      documents={attachments}
      activeDocumentId={activeAttachmentId}
      onSelectDocument={handleSelectDocument}
      isPdf={isPdf}
      fileExtension={fileExtension}
      loadingList={loadingList}
      listError={listError}
    />
  );
}
