import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { FiCheckCircle, FiChevronLeft, FiChevronRight, FiDownload, FiEye, FiUpload } from 'react-icons/fi';
import { investorDelete, investorDownload, investorGet, investorPatch, investorPost, investorUpload } from '../services/investorApi';
import BOQSheet from '../../shared/components/BOQSheet';
import UploadedBOQModal from '../../shared/components/UploadedBOQModal';
import {
  buildAttachmentFilename,
  findBoqAttachment,
  triggerBlobDownload,
} from '../../shared/utils/tenderDocuments';
import { createBoqDraft } from '../../shared/utils/boqDraft';

const STEPS = ['Details & mandatory docs', 'Download & upload BOQ', 'Review & submit'];

function formatApiErrorMessage(value, path = '') {
  if (typeof value === 'string') {
    const message = value.trim();
    if (!message || message.startsWith('<') || message.length > 500) return '';
    if (!path) return message;
    const label = path
      .replace(/^items\.(\d+)\./, (_, row) => `BOQ item ${Number(row) + 1} `)
      .replace(/\./g, ' ')
      .replace(/_/g, ' ');
    return `${label}: ${message}`;
  }
  if (Array.isArray(value)) {
    return value.map((item) => formatApiErrorMessage(item, path)).filter(Boolean).join(' ');
  }
  if (value && typeof value === 'object') {
    return Object.entries(value)
      .map(([key, item]) => formatApiErrorMessage(item, path ? `${path}.${key}` : key))
      .filter(Boolean)
      .join(' ');
  }
  return '';
}

function getApiResponseMessage(error) {
  const body = error.response?.data;
  return formatApiErrorMessage(body?.detail ?? body);
}

function getApplicationRequestError(error, action) {
  const responseMessage = getApiResponseMessage(error);
  if (responseMessage) return responseMessage;

  const status = error.response?.status;
  if (status >= 500) {
    return action === 'draft'
      ? `The application service returned HTTP ${status}. Your latest changes were not saved and the application was not submitted. Please retry.`
      : `The application service returned HTTP ${status}. Check My Applications before trying again to avoid a duplicate submission.`;
  }
  if (!error.response) {
    return action === 'draft'
      ? 'Could not reach the application service. Your latest changes were not saved and the application was not submitted.'
      : 'Could not reach the application service. Check My Applications before trying again to avoid a duplicate submission.';
  }
  if (status) return `The application request was rejected (HTTP ${status}).`;
  return action === 'draft'
    ? 'Could not save your application draft.'
    : 'Could not submit the application.';
}

const REQUIREMENT_FIELDS = [
  ['minimum_experience', 'Minimum experience'],
  ['similar_work_experience', 'Similar work experience'],
  ['required_licences', 'Required licences'],
  ['required_certifications', 'Required certifications'],
  ['financial_eligibility', 'Financial eligibility'],
  ['other_eligibility', 'Other eligibility'],
];

const BOQ_UPLOAD_CATEGORY = 'financial_boq';
const BOQ_ACCEPT = '.pdf,.xls,.xlsx,.doc,.docx,.csv,application/pdf,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const STANDARD_BID_DOCUMENT_SLOTS = [
  {
    category: 'Technical Proposal / Bid Document',
    hint: 'Optional · Upload signed technical compliance / NIT acceptance if applicable',
  },
  {
    category: 'Eligibility & Experience Proof',
    hint: 'Optional · Work orders, experience certificates or licences supporting your bid',
  },
];
const ADDITIONAL_DOCUMENT_CATEGORY = 'additional_document';
const DOCUMENT_ACCEPT = '.pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx,.csv';
const VERIFICATION_STATUS_LABELS = {
  not_submitted: 'Not submitted',
  pending: 'Pending admin review',
  under_review: 'Under review',
  verified: 'Verified',
  rejected: 'Rejected',
  resubmission_required: 'Resubmission required',
};

function Panel({ title, children }) {
  return (
    <section className="investor-panel investor-application-panel">
      <header><h2>{title}</h2></header>
      <div className="investor-application-panel-content">{children}</div>
    </section>
  );
}

function formatAmount(value) {
  if (value === null || value === undefined || value === '') return 'Not specified';
  return `₹${Number(value).toLocaleString('en-IN')}`;
}

export default function InvestorApplicationPage() {
  const { tenderId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const tenderPath = `/investor/tenders/${tenderId}`;
  const startOnBoq = location.state?.openBoq === true;
  const boqRefresh = location.state?.boqRefresh;
  const backTo = location.state?.returnTo || tenderPath;
  const backState = backTo === tenderPath && location.state?.parentReturnTo
    ? { returnTo: location.state.parentReturnTo }
    : undefined;
  const backLabel = backTo === '/investor/applications' ? 'My Applications' : 'Tender Details';
  const [tenderData, setTenderData] = useState(null);
  const [profile, setProfile] = useState(null);
  const [formData, setFormData] = useState({
    declarations: {},
    terms_accepted: false,
  });
  const [documents, setDocuments] = useState([]);
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploadingCategory, setUploadingCategory] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [downloadingBOQ, setDownloadingBOQ] = useState(false);
  const [boqDownloadError, setBoqDownloadError] = useState('');
  const [downloadingAttachmentId, setDownloadingAttachmentId] = useState(null);
  const [showUploadedBOQ, setShowUploadedBOQ] = useState(false);
  const [uploadingCompanyDocType, setUploadingCompanyDocType] = useState('');
  const [error, setError] = useState('');
  const [draftSaveFailed, setDraftSaveFailed] = useState(false);
  const ready = useRef(false);
  const skipInitialSave = useRef(true);
  const saveQueue = useRef(Promise.resolve());
  const saveTimer = useRef(null);

  const saveDraft = useCallback((data) => {
    setSaving(true);
    const request = saveQueue.current
      .catch(() => undefined)
      .then(async () => {
        const path = `/investor/tenders/${tenderId}/application-draft/`;
        try {
          return await investorPatch(path, { data });
        } catch (saveError) {
          if (![502, 503, 504].includes(saveError.response?.status)) throw saveError;
          await new Promise((resolve) => window.setTimeout(resolve, 400));
          return investorPatch(path, { data });
        }
      });
    saveQueue.current = request;
    return request
      .then((result) => {
        setError('');
        setDraftSaveFailed(false);
        return result;
      })
      .catch((saveError) => {
        setDraftSaveFailed(true);
        setError(getApplicationRequestError(saveError, 'draft'));
        throw saveError;
      })
      .finally(() => setSaving(false));
  }, [tenderId]);

  useEffect(() => {
    ready.current = false;
    skipInitialSave.current = true;
    setLoading(true);
    setError('');
    let active = true;
    Promise.all([
      investorGet(`/investor/tenders/${tenderId}/`),
      investorGet('/investor/profile/'),
      investorGet(`/investor/tenders/${tenderId}/application-draft/`),
    ])
      .then(([nextTenderData, nextProfile, draft]) => {
        if (!active) return;
        setTenderData(nextTenderData);
        setProfile(nextProfile);
        setStep(startOnBoq && nextTenderData.boq ? 1 : 0);
        const validDeclarationFields = new Set(
          REQUIREMENT_FIELDS
            .filter(([field]) => nextTenderData.tender?.[field])
            .map(([field]) => field),
        );
        const hasSavedUploadedBoqDoc = (draft.documents || []).some(
          (document) => document.category === BOQ_UPLOAD_CATEGORY,
        );
        const tenderHasBoq = Boolean(
          nextTenderData.boq || findBoqAttachment(nextTenderData.attachments || []),
        );
        setFormData({
          declarations: Object.fromEntries(
            Object.entries(draft.data?.declarations || {}).filter(([field, value]) => (
              validDeclarationFields.has(field) && typeof value === 'boolean'
            )),
          ),
          terms_accepted: draft.data?.terms_accepted === true,
          ...(tenderHasBoq ? {
            boq_submission_method: 'upload',
            ...(hasSavedUploadedBoqDoc && draft.data?.boq
              ? { boq: createBoqDraft(nextTenderData.boq, draft.data.boq) }
              : {}),
          } : {}),
        });
        setDocuments(draft.documents || []);
        ready.current = true;
        setLoading(false);
      })
      .catch((loadError) => {
        if (!active) return;
        setError(loadError.response?.data?.detail || 'Could not load the application form.');
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tenderId, startOnBoq, boqRefresh]);

  useEffect(() => {
    if (!ready.current) return undefined;
    if (skipInitialSave.current) {
      skipInitialSave.current = false;
      return undefined;
    }
    saveTimer.current = window.setTimeout(() => {
      saveTimer.current = null;
      saveDraft(formData).catch(() => undefined);
    }, 500);
    return () => {
      if (saveTimer.current !== null) {
        window.clearTimeout(saveTimer.current);
        saveTimer.current = null;
      }
    };
  }, [formData, saveDraft]);

  const tender = tenderData?.tender;
  const uploadedOrgBoq = findBoqAttachment(tenderData?.attachments || []);
  const loadUploadedOrgBOQ = useCallback(() => {
    if (!uploadedOrgBoq) return Promise.resolve(new Blob());
    return investorDownload(
      `/investor/tenders/${tenderId}/document/?attachment_id=${uploadedOrgBoq.id}`,
    );
  }, [tenderId, uploadedOrgBoq]);

  async function downloadOrgAttachment(attachment) {
    if (downloadingAttachmentId) return;
    setDownloadingAttachmentId(attachment.id);
    setError('');
    try {
      const blob = await investorDownload(
        `/investor/tenders/${tenderId}/document/?attachment_id=${attachment.id}&download=1`,
      );
      triggerBlobDownload(blob, buildAttachmentFilename(tender, attachment));
    } catch (downloadError) {
      setError(downloadError.response?.data?.detail || 'Could not download this tender document.');
    } finally {
      setDownloadingAttachmentId(null);
    }
  }
  const requirements = useMemo(
    () => REQUIREMENT_FIELDS.filter(([field]) => tender?.[field]),
    [tender],
  );
  const requiredDocuments = useMemo(
    () => Array.isArray(tender?.required_documents)
      ? tender.required_documents.map((item) => String(item).trim()).filter(Boolean)
      : [],
    [tender],
  );
  const uploadedCategories = useMemo(
    () => new Set(documents.map((document) => document.category)),
    [documents],
  );
  const additionalDocuments = useMemo(
    () => documents.filter((document) => document.is_additional),
    [documents],
  );

  function updateDeclaration(field, value) {
    setError('');
    setFormData((current) => ({
      ...current,
      declarations: { ...current.declarations, [field]: value },
    }));
  }

  async function changeStep(nextStep) {
    setError('');
    if (nextStep > step && step === 0 && !detailsComplete) {
      setError(missingDocuments.length
        ? `Upload required documents before continuing: ${missingDocuments.join(', ')}.`
        : 'Confirm each listed eligibility requirement before continuing.');
      return;
    }
    if (nextStep > step && step === 1 && !canContinueBoq) {
      setError(uploadedNletaRatesIncomplete
        ? 'The uploaded NLETA workbook has blank or zero bidder rates. Complete every item rate and upload it again.'
        : 'Download the tender BOQ, fill it offline, and upload your completed BOQ file before continuing.');
      return;
    }
    try {
      await saveDraft(formData);
      setStep(nextStep);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch {
      // Keep the investor on this step until the draft is saved.
    }
  }

  async function uploadCompanyRequiredDocument(requirement, file) {
    setError('');
    setUploadingCompanyDocType(requirement.document_type);
    const form = new FormData();
    form.append('document_type', requirement.document_type);
    form.append('title', requirement.title);
    form.append('file', file);
    try {
      await investorUpload('/investor/documents/', form);
      const refreshedProfile = await investorGet('/investor/profile/');
      setProfile(refreshedProfile);
      return true;
    } catch (uploadError) {
      setError(getApiResponseMessage(uploadError) || `Could not upload ${requirement.title}.`);
      return false;
    } finally {
      setUploadingCompanyDocType('');
    }
  }

  async function uploadDocument(category, file, title = category) {
    setError('');
    setUploadingCategory(category);
    const form = new FormData();
    form.append('category', category);
    form.append('title', title);
    form.append('file', file);
    try {
      const saved = await investorUpload(
        `/investor/tenders/${tenderId}/application-draft/documents/`,
        form,
      );
      setDocuments((current) => saved.is_additional
        ? [...current, saved]
        : [...current.filter((item) => item.category !== category), saved]);
      if (category === BOQ_UPLOAD_CATEGORY) {
        setFormData((current) => {
          const next = { ...current, boq_submission_method: 'upload' };
          if (saved.boq && tenderData?.boq) {
            next.boq = createBoqDraft(tenderData.boq, saved.boq);
          } else {
            delete next.boq;
          }
          return next;
        });
      }
      return true;
    } catch (uploadError) {
      setError(getApiResponseMessage(uploadError) || `Could not upload ${category}.`);
      return false;
    } finally {
      setUploadingCategory('');
    }
  }

  async function uploadAdditionalDocuments(event) {
    const files = Array.from(event.target.files || []);
    event.target.value = '';
    for (const file of files) {
      const uploaded = await uploadDocument(ADDITIONAL_DOCUMENT_CATEGORY, file, file.name);
      if (!uploaded) break;
    }
  }

  async function removeDocument(document) {
    setError('');
    try {
      await investorDelete(
        `/investor/tenders/${tenderId}/application-draft/documents/${document.id}/`,
      );
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      if (document.category === BOQ_UPLOAD_CATEGORY) {
        setFormData((current) => {
          const next = { ...current };
          delete next.boq;
          if (tenderHasBoq) {
            next.boq_submission_method = 'upload';
          } else {
            delete next.boq_submission_method;
          }
          return next;
        });
      }
      return true;
    } catch (deleteError) {
      setError(deleteError.response?.data?.detail || 'Could not remove this document.');
      return false;
    }
  }

  async function submitApplication() {
    setError('');
    setSubmitting(true);
    let draftSaved = false;
    try {
      await saveDraft(formData);
      draftSaved = true;
      await investorPost(`/investor/tenders/${tenderId}/apply/`, {});
      navigate('/investor/applications');
    } catch (submitError) {
      setError(getApplicationRequestError(submitError, draftSaved ? 'submission' : 'draft'));
      setSubmitting(false);
    }
  }

  async function returnToTender() {
    if (!tenderData || !profile) {
      navigate(backTo, { state: backState });
      return;
    }
    try {
      await saveDraft(formData);
      navigate(backTo, { state: backState });
    } catch {
      // Keep the investor on the form when the latest draft could not be saved.
    }
  }

  async function downloadBOQ() {
    setDownloadingBOQ(true);
    setBoqDownloadError('');
    try {
      if (uploadedOrgBoq) {
        const file = await investorDownload(
          `/investor/tenders/${tenderId}/document/?attachment_id=${uploadedOrgBoq.id}&download=1`,
        );
        triggerBlobDownload(file, buildAttachmentFilename(tender, uploadedOrgBoq));
      } else {
        const file = await investorDownload(`/investor/tenders/${tenderId}/boq/download/`);
        triggerBlobDownload(file, `${tender.tender_reference || tenderId}-BOQ.xlsx`);
      }
    } catch (downloadError) {
      setBoqDownloadError(downloadError.response?.data?.detail || 'Could not download the BOQ. Please try again.');
    } finally {
      setDownloadingBOQ(false);
    }
  }

  if (loading) {
    return <main className="investor-page"><div className="investor-state">Loading application form…</div></main>;
  }
  if (!tenderData || !profile) {
    return (
      <main className="investor-page">
        <div className="investor-state investor-state--error" role="alert">{error || 'Application form is unavailable.'}</div>
        <button type="button" className="investor-secondary-action" onClick={returnToTender}>Back to {backLabel}</button>
      </main>
    );
  }
  if (tenderData.application) {
    return (
      <main className="investor-page">
        <div className="investor-state">An application already exists for this tender.</div>
        <Link className="investor-primary-action" to="/investor/applications">Open My Applications</Link>
      </main>
    );
  }
  if (tender.phase !== 'open') {
    return (
      <main className="investor-page">
        <div className="investor-state">Applications are not open for this tender.</div>
        <Link className="investor-secondary-action" to={`/investor/tenders/${tenderId}`}>Back to Tender</Link>
      </main>
    );
  }
  if (!tender.is_registered) {
    return (
      <main className="investor-page">
        <div className="investor-state">The tender registration payment must be approved before you can continue this application.</div>
        <Link
          className="investor-primary-action"
          to={`/investor/tenders/${tenderId}/registration-payment`}
          state={{ returnTo: backTo, parentReturnTo: location.state?.parentReturnTo }}
        >
          Review Registration Payment
        </Link>
      </main>
    );
  }

  const canSubmitDeclarations = requirements.every(([field]) => formData.declarations[field] === true);
  const requiredUploadedCategories = new Set(
    documents.filter((document) => !document.is_additional).map((document) => document.category),
  );
  const missingDocuments = requiredDocuments.filter((category) => !requiredUploadedCategories.has(category));
  const tenderHasBoq = Boolean(uploadedOrgBoq || tenderData.boq);
  const uploadedBoqDoc = documents.find((document) => document.category === BOQ_UPLOAD_CATEGORY) || null;
  const uploadedBoqPresent = Boolean(uploadedBoqDoc);
  const uploadedNletaRatesIncomplete = Boolean(
    uploadedBoqPresent
    && formData.boq?.items?.length
    && !formData.boq.items.every((item) => Number(item.bidder_rate) > 0),
  );
  const canSubmitBoq = !tenderHasBoq || (uploadedBoqPresent && !uploadedNletaRatesIncomplete);
  const canContinueBoq = canSubmitBoq;
  const companyMissingFields = profile.missing_company_information || [];
  const companyRequiredDocs = Array.isArray(profile.required_documents) ? profile.required_documents : [];
  const missingCompanyDocs = companyRequiredDocs.filter((document) => !document.document_id);
  const requiredCompanyDocumentsUploaded = companyRequiredDocs.length > 0 && missingCompanyDocs.length === 0;
  const companyProfileComplete = companyMissingFields.length === 0 && requiredCompanyDocumentsUploaded;
  const verificationStatusLabel = VERIFICATION_STATUS_LABELS[profile.verification_status]
    || 'Not submitted';
  const profileBlockMessage = 'Complete the required company details and upload all mandatory company documents before final submission.';
  const detailsComplete = canSubmitDeclarations && missingDocuments.length === 0;
  const stepComplete = [
    detailsComplete,
    canSubmitBoq,
    detailsComplete && canSubmitBoq && formData.terms_accepted && companyProfileComplete,
  ];
  const canSubmitApplication = stepComplete[2];

  return (
    <main className="investor-page investor-application-page">
      <div className="investor-page-heading">
        <div>
          <nav className="investor-breadcrumb" aria-label="Breadcrumb">
            <Link
              to={backTo}
              state={backState}
              onClick={(event) => {
                event.preventDefault();
                returnToTender();
              }}
            >
              {backLabel}
            </Link><b>/</b><strong>Application</strong>
          </nav>
          <h1>Apply for {tender.tender_title}</h1>
          <p>{tender.tender_reference} · {tender.organisation_name}</p>
        </div>
        <button type="button" className="investor-secondary-action" onClick={returnToTender} disabled={saving || submitting}>
          Back to {backLabel}
        </button>
      </div>

      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}
      <div className="investor-application-progress" aria-label="Application steps">
        {STEPS.map((label, index) => (
          <button
            type="button"
            className={`investor-application-step ${index === step ? 'investor-application-step--active' : ''} ${stepComplete[index] ? 'investor-application-step--complete' : ''} ${index < step && !stepComplete[index] ? 'investor-application-step--incomplete' : ''}`}
            key={label}
            onClick={() => index < step && changeStep(index)}
            disabled={index >= step || saving || submitting}
            aria-current={index === step ? 'step' : undefined}
          >
            <span aria-hidden="true">{stepComplete[index] && <FiCheckCircle />}</span>
            <strong>{label}</strong>
          </button>
        ))}
      </div>
      <div className="investor-application-save-status" role="status">
        {boqRefresh
          ? 'BOQ changes saved and reloaded.'
          : saving
          ? 'Saving draft…'
          : uploadingCategory
            ? 'Uploading document…'
            : draftSaveFailed
              ? 'Your latest application changes are not saved.'
              : 'Your application is saved as you go.'}
      </div>

      {step === 0 && (
        <div className="investor-application-content">
          <Panel title="Company profile & mandatory company documents">
            <div className="investor-application-summary-grid">
              <div><span>Company</span><strong>{profile.legal_company_name || 'Not completed'}</strong></div>
              <div><span>Admin verification</span><strong>{verificationStatusLabel}</strong></div>
              <div><span>Profile completion</span><strong>{profile.completion_percentage ?? 0}%</strong></div>
            </div>
            {companyMissingFields.length > 0 && (
              <div className="investor-application-note investor-application-note--error">
                <strong>Missing company profile details ({companyMissingFields.length}):</strong>{' '}
                {companyMissingFields.map((item) => item.label).join(', ')}.{' '}
                <Link to="/investor/profile">Complete Company Profile</Link>
              </div>
            )}
            <div style={{ marginTop: '12px' }}>
              <p className="investor-application-note">
                Upload all mandatory company KYC documents below if not already uploaded on your Company Profile. Admin verification does not block application submission once all mandatory files and fields are complete.
              </p>
              {companyRequiredDocs.map((reqDoc) => {
                const uploaded = Boolean(reqDoc.document_id);
                const busyThisDoc = uploadingCompanyDocType === reqDoc.document_type;
                return (
                  <div className="investor-application-upload-card" key={reqDoc.document_type}>
                    <div>
                      <strong>
                        {reqDoc.title}
                        <span className="investor-required-mark" aria-hidden="true"> *</span>
                      </strong>
                      <small>
                        {uploaded
                          ? `Uploaded: ${reqDoc.file_name} (${String(reqDoc.status || 'pending').replaceAll('_', ' ')})`
                          : 'Mandatory · Not uploaded'}
                      </small>
                    </div>
                    <label className="investor-secondary-action">
                      <FiUpload aria-hidden="true" />
                      {busyThisDoc ? 'Uploading…' : uploaded ? 'Replace file' : 'Upload file'}
                      <input
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                        aria-label={`Upload mandatory ${reqDoc.title}`}
                        disabled={Boolean(uploadingCompanyDocType) || Boolean(uploadingCategory) || saving || submitting}
                        onChange={(event) => {
                          const file = event.target.files?.[0];
                          if (file) uploadCompanyRequiredDocument(reqDoc, file);
                          event.target.value = '';
                        }}
                      />
                    </label>
                  </div>
                );
              })}
            </div>
          </Panel>
          <Panel title="Tender conditions">
            <div className="investor-application-summary-grid">
              <div><span>Registration deadline</span><strong>{tender.bid_submission_start ? new Date(tender.bid_submission_start).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : 'Not set'}</strong></div>
              <div><span>Bid deadline</span><strong>{tender.bid_submission_deadline?.replace('T', ' ').slice(0, 16) || 'Not set'}</strong></div>
              <div><span>Tender fee</span><strong>{formatAmount(tender.tender_fee)}</strong></div>
              <div><span>EMD</span><strong>{formatAmount(tender.emd_amount)}</strong></div>
            </div>
            <p className="investor-application-note">
              Tender fee and EMD are separate tender requirements; they are not the registration payment.
            </p>
            {[
              ['Scope of work', tender.detailed_work_description],
              ['Technical specifications', tender.technical_specifications],
              ['Safety and inspection requirements', tender.safety_requirements],
              ['Applicable standards', tender.inspection_requirements],
              ['Minimum relevant experience', tender.minimum_experience],
              ['Experience categories', tender.similar_work_experience],
              ['Technical manpower', tender.technical_manpower],
              ['Eligibility criteria', tender.other_eligibility],
              ['Required licences', tender.required_licences],
              ['Required certifications', tender.required_certifications],
              ['Financial eligibility', tender.financial_eligibility],
              ['Commercial conditions', tender.commercial_conditions],
              ['Payment terms', tender.payment_terms],
              ['General terms', tender.general_terms],
              ['Contract conditions', tender.contract_conditions],
              ['Taxes', tender.applicable_taxes],
            ].filter(([, value]) => value).map(([label, value]) => (
              <div className="investor-condition" key={label}><h4>{label}</h4><p style={{ whiteSpace: 'pre-line' }}>{value}</p></div>
            ))}
            {tenderData.attachments?.length > 0 && (
              <div className="investor-condition">
                <h4>Uploaded tender documents</h4>
                {tenderData.attachments.map((item) => (
                  <div key={item.id} style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                    <span>{item.title}</span>
                    <Link
                      className="investor-secondary-action"
                      to={`/investor/tenders/${tenderId}/document?attachment=${item.id}`}
                      state={{ returnTo: `/investor/tenders/${tenderId}/apply` }}
                    >
                      <FiEye aria-hidden="true" /> View
                    </Link>
                    <button
                      type="button"
                      className="investor-secondary-action"
                      disabled={downloadingAttachmentId === item.id}
                      onClick={() => downloadOrgAttachment(item)}
                    >
                      <FiDownload aria-hidden="true" /> {downloadingAttachmentId === item.id ? 'Downloading…' : 'Download'}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        <Panel title="Eligibility confirmations">
          <p className="investor-application-note">Confirm each listed requirement. These answers will be submitted with your application.</p>
          {requirements.length ? requirements.map(([field, label]) => (
            <label className="investor-application-declaration" key={field}>
              <input
                type="checkbox"
                checked={formData.declarations[field] === true}
                onChange={(event) => updateDeclaration(field, event.target.checked)}
              />
              <span><strong>{label}</strong><small>{tender[field]}</small></span>
            </label>
          )) : <p>This tender has no additional eligibility requirements listed.</p>}
          {!canSubmitDeclarations && (
            <p className="investor-application-note investor-application-note--error">
              Confirm every listed requirement before continuing.
            </p>
          )}
        </Panel>
        <Panel title="Tender bid documents">
          <p className="investor-application-note">
            {requiredDocuments.length
              ? 'Upload each mandatory document requested for this tender before continuing.'
              : 'Upload supporting technical / eligibility bid documents to accompany your application (your filled BOQ is uploaded in the next step).'}
          </p>
          {requiredDocuments.map((category) => {
            const existing = documents.find((document) => (
              !document.is_additional && document.category === category
            ));
            return (
              <div className="investor-application-upload-card" key={category}>
                <div>
                  <strong>{category}<span className="investor-required-mark" aria-hidden="true"> *</span></strong>
                  <small>{existing ? `Uploaded: ${existing.filename}` : 'Mandatory · Not uploaded'}</small>
                </div>
                <label className="investor-secondary-action">
                  <FiUpload aria-hidden="true" />
                  {uploadingCategory === category ? 'Uploading…' : existing ? 'Replace file' : 'Choose file'}
                  <input
                    type="file"
                    accept={DOCUMENT_ACCEPT}
                    aria-label={`Upload required ${category}`}
                    aria-required="true"
                    disabled={Boolean(uploadingCategory) || saving || submitting}
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      if (file) uploadDocument(category, file);
                      event.target.value = '';
                    }}
                  />
                </label>
                {existing && (
                  <button
                    type="button"
                    className="investor-application-remove"
                    disabled={Boolean(uploadingCategory) || saving || submitting}
                    onClick={() => removeDocument(existing)}
                  >
                    Remove
                  </button>
                )}
              </div>
            );
          })}
          {STANDARD_BID_DOCUMENT_SLOTS.filter(
            (slot) => !requiredDocuments.includes(slot.category),
          ).map((slot) => {
            const existing = documents.find((document) => (
              !document.is_additional && document.category === slot.category
            ));
            return (
              <div className="investor-application-upload-card" key={slot.category}>
                <div>
                  <strong>{slot.category}</strong>
                  <small>{existing ? `Uploaded: ${existing.filename}` : slot.hint}</small>
                </div>
                <label className="investor-secondary-action">
                  <FiUpload aria-hidden="true" />
                  {uploadingCategory === slot.category ? 'Uploading…' : existing ? 'Replace file' : 'Choose file'}
                  <input
                    type="file"
                    accept={DOCUMENT_ACCEPT}
                    aria-label={`Upload ${slot.category}`}
                    disabled={Boolean(uploadingCategory) || saving || submitting}
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      if (file) uploadDocument(slot.category, file);
                      event.target.value = '';
                    }}
                  />
                </label>
                {existing && (
                  <button
                    type="button"
                    className="investor-application-remove"
                    disabled={Boolean(uploadingCategory) || saving || submitting}
                    onClick={() => removeDocument(existing)}
                  >
                    Remove
                  </button>
                )}
              </div>
            );
          })}
          {missingDocuments.length > 0 && (
            <p className="investor-application-note investor-application-note--error" role="alert">
              Still required: {missingDocuments.join(', ')}.
            </p>
          )}
        </Panel>
        <Panel title="Additional documents (optional)">
          <p className="investor-application-note">Attach any supporting documents you want the Organisation to receive with your application. These do not replace required documents.</p>
          {additionalDocuments.map((document) => (
            <div className="investor-application-document-row" key={document.id}>
              <span><FiUpload aria-hidden="true" /> {document.filename}</span>
              <button
                type="button"
                className="investor-application-remove"
                disabled={Boolean(uploadingCategory) || saving || submitting}
                onClick={() => removeDocument(document)}
              >
                Remove
              </button>
            </div>
          ))}
          <div className="investor-application-upload-card investor-application-upload-card--additional">
            <div>
              <strong>Other supporting files</strong>
              <small>Optional · PDF, image, Word, Excel or CSV · You may select multiple files</small>
            </div>
            <label className="investor-secondary-action">
              <FiUpload aria-hidden="true" />
              {uploadingCategory === ADDITIONAL_DOCUMENT_CATEGORY ? 'Uploading…' : 'Add documents'}
              <input
                type="file"
                multiple
                accept={DOCUMENT_ACCEPT}
                aria-label="Upload optional additional documents"
                disabled={Boolean(uploadingCategory) || saving || submitting}
                onChange={uploadAdditionalDocuments}
              />
            </label>
          </div>
        </Panel>
        </div>
      )}

      {step === 1 && (
        <Panel title="Download & Upload BOQ (Financial Offer)">
          <div className="investor-application-summary-grid">
            <div><span>Tender fee</span><strong>{formatAmount(tender.tender_fee)}</strong></div>
            <div><span>EMD</span><strong>{formatAmount(tender.emd_amount)}</strong></div>
            {tender.emd_exemption_conditions && <div className="investor-application-summary-wide"><span>EMD exemption conditions</span><strong>{tender.emd_exemption_conditions}</strong></div>}
          </div>
          {tenderHasBoq ? (
            <>
              <p className="investor-application-note">
                1) Download the tender BOQ file below. 2) Fill and edit your rates offline. 3) Upload your completed BOQ file below. Your submitted BOQ remains confidential until authorised financial bid opening.
              </p>
              <div className="investor-application-upload-card">
                <div>
                  <strong>1. Download Tender BOQ</strong>
                  <small>{uploadedOrgBoq ? uploadedOrgBoq.title : `${tender.tender_reference || tenderId}-BOQ.xlsx`}</small>
                </div>
                {uploadedOrgBoq && (
                  <button
                    type="button"
                    className="investor-secondary-action"
                    onClick={() => setShowUploadedBOQ(true)}
                  >
                    <FiEye aria-hidden="true" /> View BOQ
                  </button>
                )}
                <button
                  type="button"
                  className="investor-secondary-action"
                  disabled={downloadingBOQ || submitting}
                  onClick={downloadBOQ}
                >
                  <FiDownload aria-hidden="true" /> {downloadingBOQ ? 'Downloading…' : 'Download BOQ'}
                </button>
              </div>
              {boqDownloadError && (
                <p className="investor-application-note investor-application-note--error" role="alert">
                  {boqDownloadError}
                </p>
              )}
              {!uploadedOrgBoq && tenderData.boq && (
                <BOQSheet
                  tender={tender}
                  boq={tenderData.boq}
                  editable={false}
                  onDownload={downloadBOQ}
                  downloading={downloadingBOQ || submitting}
                  downloadError={boqDownloadError}
                />
              )}
              <div className="investor-application-upload-card">
                <div>
                  <strong>
                    2. Upload Completed / Filled BOQ
                    <span className="investor-required-mark" aria-hidden="true"> *</span>
                  </strong>
                  <small>
                    {uploadedBoqDoc
                      ? `Uploaded: ${uploadedBoqDoc.filename}`
                      : 'Required · Download the tender BOQ, fill/edit your rates offline, then upload PDF or Excel (.xls / .xlsx).'}
                  </small>
                </div>
                <label className="investor-secondary-action">
                  <FiUpload aria-hidden="true" />
                  {uploadingCategory === BOQ_UPLOAD_CATEGORY
                    ? 'Uploading…'
                    : uploadedBoqDoc
                      ? 'Replace BOQ file'
                      : 'Upload filled BOQ'}
                  <input
                    type="file"
                    accept={BOQ_ACCEPT}
                    aria-label="Upload completed BOQ"
                    disabled={Boolean(uploadingCategory) || saving || submitting}
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      if (file) uploadDocument(BOQ_UPLOAD_CATEGORY, file, file.name);
                      event.target.value = '';
                    }}
                  />
                </label>
                {uploadedBoqDoc && (
                  <button
                    type="button"
                    className="investor-application-remove"
                    disabled={Boolean(uploadingCategory) || saving || submitting}
                    onClick={() => removeDocument(uploadedBoqDoc)}
                  >
                    Remove
                  </button>
                )}
              </div>
              {!canSubmitBoq && (
                <p className="investor-application-note investor-application-note--error" role="alert">
                  {uploadedNletaRatesIncomplete
                    ? 'The uploaded NLETA workbook has blank or zero bidder rates. Complete every item rate and upload it again.'
                    : 'Upload your filled BOQ file to continue.'}
                </p>
              )}
            </>
          ) : (
            <p className="investor-application-note">
              Tender fee and EMD are separate from the registration fee. No BOQ file has been attached to this tender.
            </p>
          )}
        </Panel>
      )}

      {step === 2 && (
        <div className="investor-application-content">
          <Panel title="Application review">
            <div className="investor-application-summary-grid">
              <div><span>Tender</span><strong>{tender.tender_reference} · {tender.tender_title}</strong></div>
              <div><span>Company</span><strong>{profile.legal_company_name}</strong></div>
              <div><span>Company mandatory docs</span><strong>{companyRequiredDocs.filter((doc) => Boolean(doc.document_id)).length} of {companyRequiredDocs.length} uploaded</strong></div>
              <div><span>Eligibility confirmations</span><strong>{canSubmitDeclarations ? 'Complete' : 'Incomplete'}</strong></div>
              <div><span>Tender-required docs</span><strong>{missingDocuments.length ? `${missingDocuments.length} missing` : 'Complete'}</strong></div>
              <div><span>Completed BOQ upload</span><strong>{!tenderHasBoq ? 'Not applicable' : uploadedBoqDoc ? (uploadedNletaRatesIncomplete ? 'Rates incomplete' : `Uploaded (${uploadedBoqDoc.filename})`) : 'Not uploaded'}</strong></div>
              <div><span>Additional documents</span><strong>{additionalDocuments.length} uploaded</strong></div>
            </div>
            {missingDocuments.length > 0 && <p className="investor-application-note investor-application-note--error">Missing tender documents: {missingDocuments.join(', ')}</p>}
            {!canSubmitDeclarations && <p className="investor-application-note investor-application-note--error">Confirm all listed eligibility requirements before submitting.</p>}
            {tenderHasBoq && !canSubmitBoq && (
              <p className="investor-application-note investor-application-note--error">
                {uploadedNletaRatesIncomplete
                  ? 'The uploaded NLETA workbook still has blank or zero bidder rates. Go back, complete every rate, and upload the workbook again.'
                  : 'Go back to Step 2, download the BOQ, fill/edit it, and upload your completed BOQ file.'}
              </p>
            )}
            {!companyProfileComplete && (
              <p className="investor-application-note investor-application-note--error">
                {profileBlockMessage}
                {companyMissingFields.length > 0 ? ` Missing profile fields: ${companyMissingFields.map((item) => item.label).join(', ')}.` : ''}
                {missingCompanyDocs.length > 0 ? ` Missing company documents: ${missingCompanyDocs.map((item) => item.title).join(', ')}.` : ''}{' '}
                <Link to="/investor/profile">Complete Profile</Link>
              </p>
            )}
            <p className="investor-application-note">Admin verification status is available during evaluation; it is not required to submit this application.</p>
          </Panel>
          <Panel title="Declaration">
            <label className="investor-application-declaration investor-application-terms">
              <input
                type="checkbox"
                checked={formData.terms_accepted}
                onChange={(event) => {
                  setError('');
                  setFormData((current) => ({ ...current, terms_accepted: event.target.checked }));
                }}
              />
              <span><strong>I confirm the information and uploaded documents are accurate, and agree to the tender conditions.</strong></span>
            </label>
            {tender.general_terms && <p className="investor-application-note">{tender.general_terms}</p>}
          </Panel>
        </div>
      )}

      <div className="investor-application-navigation">
        <button
          type="button"
          className="investor-secondary-action"
          disabled={step === 0 || saving || submitting}
          onClick={() => changeStep(step - 1)}
        >
          <FiChevronLeft aria-hidden="true" /> Previous
        </button>
        <span className="investor-application-navigation-label">{STEPS[step]}</span>
        {step < STEPS.length - 1 ? (
          <button
            type="button"
            className="investor-primary-action"
            disabled={saving || submitting || (step === 0 && !detailsComplete) || (step === 1 && !canContinueBoq)}
            onClick={() => changeStep(step + 1)}
          >
            Next <FiChevronRight aria-hidden="true" />
          </button>
        ) : (
          <button
            type="button"
            className="investor-primary-action"
            disabled={saving || submitting || !formData.terms_accepted || !canSubmitApplication}
            onClick={submitApplication}
          >
            {submitting ? 'Applying…' : 'Apply'}
          </button>
        )}
      </div>
      {showUploadedBOQ && uploadedOrgBoq && (
        <UploadedBOQModal
          tender={tender}
          attachment={uploadedOrgBoq}
          loadBlob={loadUploadedOrgBOQ}
          onClose={() => setShowUploadedBOQ(false)}
        />
      )}
    </main>
  );
}
