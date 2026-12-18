import { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import BOQSheet from '../../shared/components/BOQSheet';
import { createBoqDraft, updateBoqDraftItem } from '../../shared/utils/boqDraft';
import {
  investorDelete,
  investorDownload,
  investorGet,
  investorPatch,
} from '../services/investorApi';

const BOQ_UPLOAD_CATEGORY = 'financial_boq';
const DECLARATION_FIELDS = [
  'minimum_experience',
  'similar_work_experience',
  'required_licences',
  'required_certifications',
  'financial_eligibility',
  'other_eligibility',
];

function getErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
}

export default function InvestorBOQEditorPage() {
  const { tenderId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [tenderData, setTenderData] = useState(null);
  const [applicationData, setApplicationData] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [boqDraft, setBoqDraft] = useState(null);
  const [boqEditing, setBoqEditing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [confirmWorkbookReplacement, setConfirmWorkbookReplacement] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [downloadError, setDownloadError] = useState('');
  const uploadedBoq = useMemo(
    () => documents.find((document) => document.category === BOQ_UPLOAD_CATEGORY),
    [documents],
  );
  const returnTo = location.state?.returnTo || `/investor/tenders/${tenderId}#boq`;

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([
      investorGet(`/investor/tenders/${tenderId}/`),
      investorGet(`/investor/tenders/${tenderId}/application-draft/`),
    ])
      .then(([nextTenderData, savedDraft]) => {
        if (!active) return;
        const savedData = savedDraft.data || {};
        const nextBoq = createBoqDraft(nextTenderData.boq, savedData.boq);
        const nextDocuments = savedDraft.documents || [];
        setTenderData(nextTenderData);
        setApplicationData({
          declarations: savedData.declarations || {},
          terms_accepted: savedData.terms_accepted === true,
          boq_submission_method: savedData.boq_submission_method || 'portal',
        });
        setDocuments(nextDocuments);
        setBoqDraft(nextBoq);
        setBoqEditing(
          savedData.boq_submission_method !== 'upload'
          || !nextDocuments.some((document) => document.category === BOQ_UPLOAD_CATEGORY),
        );
      })
      .catch((loadError) => {
        if (active) setError(getErrorMessage(loadError, 'Could not load the tender BOQ.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [tenderId]);

  const tender = tenderData?.tender;
  const canEdit = Boolean(
    tenderData?.boq
    && tender?.phase === 'open'
    && (tender?.is_registered || tender?.registration_payment_status === 'approved')
    && !tenderData?.application,
  );

  function updateBoqItem(index, field, value) {
    setError('');
    setMessage('');
    setBoqDraft((current) => updateBoqDraftItem(current, index, field, value));
  }

  async function downloadBOQ() {
    setDownloading(true);
    setDownloadError('');
    try {
      const file = await investorDownload(`/investor/tenders/${tenderId}/boq/download/`);
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${tender?.tender_reference || tenderId}-BOQ.xlsx`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (downloadError) {
      setDownloadError(getErrorMessage(downloadError, 'Could not download the BOQ workbook.'));
    } finally {
      setDownloading(false);
    }
  }

  async function saveChanges() {
    const ratesComplete = Boolean(
      boqDraft?.items?.length === tenderData?.boq?.items?.length
      && boqDraft.items.every((item) => Number(item.bidder_rate) > 0),
    );
    if (uploadedBoq && !ratesComplete) {
      setError('Complete every bidder rate in the editor before replacing the uploaded workbook.');
      return;
    }
    setSaving(true);
    setError('');
    setMessage('');
    let returnAfterSave = false;
    try {
      if (uploadedBoq) {
        await investorDelete(
          `/investor/tenders/${tenderId}/application-draft/documents/${uploadedBoq.id}/`,
        );
        setDocuments((current) => current.filter((document) => document.id !== uploadedBoq.id));
      }

      const declarations = Object.fromEntries(
        Object.entries(applicationData.declarations || {}).filter(([field, value]) => (
          DECLARATION_FIELDS.includes(field)
          && Boolean(tender[field])
          && typeof value === 'boolean'
        )),
      );
      const savedDraft = await investorPatch(
        `/investor/tenders/${tenderId}/application-draft/`,
        {
          data: {
            declarations,
            terms_accepted: applicationData.terms_accepted,
            boq: boqDraft,
            boq_submission_method: 'portal',
          },
        },
      );
      setApplicationData({
        declarations: savedDraft.data?.declarations || declarations,
        terms_accepted: savedDraft.data?.terms_accepted === true,
        boq_submission_method: 'portal',
      });
      setDocuments(savedDraft.documents || []);
      setBoqDraft(createBoqDraft(tenderData.boq, savedDraft.data?.boq || boqDraft));
      setBoqEditing(false);
      setConfirmWorkbookReplacement(false);
      setMessage('BOQ changes saved for this tender. The same draft is used across Investor tender pages.');
      returnAfterSave = true;
    } catch (saveError) {
      setError(getErrorMessage(saveError, 'Could not save your BOQ changes.'));
    } finally {
      setSaving(false);
    }

    if (returnAfterSave) {
      const returnState = location.state?.returnState;
      navigate(returnTo, {
        replace: true,
        state: {
          ...(returnState && typeof returnState === 'object' && !Array.isArray(returnState)
            ? returnState
            : {}),
          boqRefresh: Date.now(),
        },
      });
    }
  }

  function handleSave() {
    setError('');
    setMessage('');
    if (uploadedBoq) {
      setConfirmWorkbookReplacement(true);
      return;
    }
    saveChanges();
  }

  if (loading) {
    return <main className="investor-page"><div className="investor-state">Loading tender BOQ…</div></main>;
  }

  if (!tenderData || !tender || !tenderData.boq) {
    return (
      <main className="investor-page">
        <div className="investor-state investor-state--error" role="alert">
          {error || 'A published BOQ is not available for this tender.'}
        </div>
      </main>
    );
  }

  if (tenderData.application) {
    return (
      <main className="investor-page">
        <div className="investor-state investor-state--error">
          This application has been submitted. Its BOQ is locked.
        </div>
        <button type="button" className="investor-secondary-action" onClick={() => navigate(returnTo, { state: location.state?.returnState })}>
          Back
        </button>
      </main>
    );
  }

  return (
    <main className="investor-page investor-boq-editor-page">
      <div className="investor-page-heading">
        <div>
          <nav className="investor-breadcrumb" aria-label="Breadcrumb">
            <span>Investor Workspace</span><b>/</b><strong>Tender BOQ Editor</strong>
          </nav>
          <h1>Edit Tender BOQ</h1>
          <p>{tender.tender_reference} · {tender.tender_title}</p>
        </div>
        <button
          type="button"
          className="investor-secondary-action"
          onClick={() => navigate(returnTo, { state: location.state?.returnState })}
          disabled={saving}
        >
          Back
        </button>
      </div>

      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      {!canEdit && (
        <div className="investor-state investor-state--error">
          BOQ editing is available only to a registered Investor while this tender is open.
        </div>
      )}
      {confirmWorkbookReplacement && uploadedBoq && (
        <div className="investor-boq-editor-confirmation" role="alert">
          <p>Saving these changes will remove the uploaded workbook and use the BOQ edited here instead.</p>
          <div>
            <button type="button" className="investor-primary-action" onClick={saveChanges} disabled={saving}>
              {saving ? 'Saving…' : 'Replace workbook and save changes'}
            </button>
            <button
              type="button"
              className="investor-secondary-action"
              onClick={() => setConfirmWorkbookReplacement(false)}
              disabled={saving}
            >
              Keep uploaded workbook
            </button>
          </div>
        </div>
      )}
      <BOQSheet
        tender={tender}
        boq={tenderData.boq}
        editable={boqEditing && canEdit && !saving}
        draft={boqDraft}
        onItemChange={updateBoqItem}
        canEdit={!boqEditing && canEdit && !saving}
        onEdit={() => {
          setError('');
          setMessage('');
          setBoqEditing(true);
        }}
        onDownload={downloadBOQ}
        downloading={downloading || saving}
        downloadError={downloadError}
        onSave={handleSave}
        saving={saving}
        saveMessage={message}
        saveError={error}
        saveLabel="Save Changes"
        infoMessage={uploadedBoq
          ? 'A workbook is currently attached. You can edit the imported values; saving will replace that workbook after confirmation.'
          : ''}
      />
    </main>
  );
}
