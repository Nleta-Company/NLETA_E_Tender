import { useCallback } from 'react';
import { useParams } from 'react-router-dom';
import { organisationDownload } from '../../shared/auth/organisationApi';
import TenderDocumentViewerPage from '../../shared/components/TenderDocumentViewerPage';

export default function OrganisationTenderDocumentPage() {
  const { tenderId } = useParams();
  const loadDocument = useCallback(
    () => organisationDownload(`/organisation/tenders/${tenderId}/document/`),
    [tenderId],
  );

  return (
    <TenderDocumentViewerPage
      loadDocument={loadDocument}
      backTo="/organisation/tenders"
      filename={`NLETA-Tender-${tenderId}.pdf`}
    />
  );
}
