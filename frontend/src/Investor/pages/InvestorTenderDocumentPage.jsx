import { useCallback } from 'react';
import { useLocation, useParams } from 'react-router-dom';
import { investorDownload } from '../services/investorApi';
import TenderDocumentViewerPage from '../../shared/components/TenderDocumentViewerPage';

export default function InvestorTenderDocumentPage() {
  const { tenderId } = useParams();
  const location = useLocation();
  const loadDocument = useCallback(
    () => investorDownload(`/investor/tenders/${tenderId}/document/`),
    [tenderId],
  );
  const tenderPath = `/investor/tenders/${tenderId}`;
  const backTo = location.state?.returnTo || tenderPath;
  const backState = backTo === tenderPath && location.state?.parentReturnTo
    ? { returnTo: location.state.parentReturnTo }
    : undefined;

  return (
    <TenderDocumentViewerPage
      loadDocument={loadDocument}
      backTo={backTo}
      backState={backState}
      filename={`NLETA-Tender-${tenderId}.pdf`}
    />
  );
}
