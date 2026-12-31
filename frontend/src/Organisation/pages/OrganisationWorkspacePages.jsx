import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { FiAlertCircle, FiBriefcase, FiCheckCircle, FiClock, FiDownload, FiEye, FiFileText, FiFilter, FiShield, FiTrash2, FiUpload, FiX } from 'react-icons/fi';
import {
  organisationDownload,
  organisationGet,
  organisationUpload,
  organisationWrite,
} from '../../shared/auth/organisationApi';
import InvestorProfileAvatar from '../../Investor/components/InvestorProfileAvatar';
import { nletaContactDetails } from '../../shared/config/contactDetails';
import { useAuth } from '../../shared/auth/AuthContext';
import { apiFileUrl } from '../../config/env';
import CopyableValue from '../../shared/components/CopyableValue';
import BOQSheet from '../../shared/components/BOQSheet';
import UploadedBOQModal from '../../shared/components/UploadedBOQModal';
import { findBoqAttachment, findNitAttachment } from '../../shared/utils/tenderDocuments';
import ProfileAvatar from '../../shared/components/ProfileAvatar';
import MandatoryDocumentsModal from '../components/MandatoryDocumentsModal';

const COMPANY_VERIFICATION_LABELS = {
  not_submitted: 'Not submitted',
  pending: 'Pending admin review',
  under_review: 'Under review',
  verified: 'Verified',
  rejected: 'Rejected',
  resubmission_required: 'Resubmission required',
};

function PageHeader({ section, title, description, action }) {
  return (
    <div className="organisation-page-heading">
      <div>
        <nav className="organisation-breadcrumb" aria-label="Breadcrumb">
          <span>{section}</span><b>/</b><strong>{title}</strong>
        </nav>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}

function Panel({ title, action, children }) {
  return (
    <section className="organisation-panel">
      <div className="organisation-panel-heading">
        <h2>{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function BidderIdentity({ bid }) {
  if (!bid) return null;
  return (
    <div className="organisation-bidder-identity">
      {bid.bidder_profile_image_url && (
        <InvestorProfileAvatar
          profile={{ has_profile_image: true }}
          name={bid.bidder_name}
          className="organisation-bidder-avatar"
          imageEndpoint={bid.bidder_profile_image_url}
          getImage={organisationGet}
          downloadImage={organisationDownload}
        />
      )}
      <span>{bid.bidder_name}</span>
    </div>
  );
}

const paymentMethodLabels = {
  upi: 'UPI',
  neft: 'NEFT',
  cheque: 'Cheque',
  bank_transfer: 'Bank transfer',
  other: 'Other',
};

const PAYMENT_BENEFICIARY_NAME = 'National Lift Escalator Testing Agency';

const documentStatusLabels = {
  missing: 'Missing',
  verification_pending: 'Uploaded · Verification Pending',
  verified: 'Verified',
  rejected: 'Rejected',
};

function formatDocumentSize(size) {
  if (!Number.isFinite(size)) return '';
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function OrganisationDocumentCard({ requirement, document, busy, editable, uploadFeedback, onUpload, onDelete, onExemption, onPreview, gstinExemptionAllowed }) {
  const [exemptionOpen, setExemptionOpen] = useState(false);
  const [exemptionReason, setExemptionReason] = useState('');
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const fileInputId = `organisation-document-${requirement.document_type}`;
  const hasFile = Boolean(document?.file_name && !document.is_exempt);
  const StatusIcon = requirement.status === 'verified'
    ? FiCheckCircle
    : requirement.status === 'rejected' || requirement.status === 'missing'
      ? FiAlertCircle
      : FiClock;
  const uploadStatusLabel = {
    uploading: 'Uploading…',
    success: 'Upload successful',
    error: 'Upload failed',
    warning: 'Uploaded · refresh needed',
  }[uploadFeedback?.status];

  function openDocument() {
    if (hasFile) onPreview(document);
  }

  function handleCardKeyDown(event) {
    if ((event.key === 'Enter' || event.key === ' ') && hasFile) {
      event.preventDefault();
      openDocument();
    }
  }

  function submitExemption(event) {
    event.preventDefault();
    onExemption(requirement.document_type, exemptionReason)
      .then((submitted) => {
        if (submitted) {
          setExemptionOpen(false);
          setExemptionReason('');
        }
      });
  }

  return (
    <article
      className={`organisation-document-card status-card-${requirement.status || 'missing'}${hasFile ? ' is-openable' : ''}`}
      data-document-type={requirement.document_type}
      id={`document-${requirement.document_type}`}
      tabIndex={hasFile ? 0 : -1}
      role={hasFile ? 'button' : undefined}
      aria-label={hasFile ? `Open ${requirement.title}` : undefined}
      onClick={openDocument}
      onKeyDown={handleCardKeyDown}
    >
      {hasFile ? (
        <div className="organisation-document-thumbnail" aria-hidden="true">
          {document.file_type === 'application/pdf'
            ? <iframe title="" tabIndex={-1} src={apiFileUrl(document.preview_url)} />
            : document.file_type?.startsWith('image/')
              ? <img src={apiFileUrl(document.preview_url)} alt="" />
              : <div className="organisation-document-thumbnail-placeholder"><FiFileText /></div>}
          <div className="organisation-document-thumbnail-blur" />
          <span>{document.file_type === 'application/pdf' ? 'PDF' : 'IMAGE'}</span>
        </div>
      ) : (
        <div className="organisation-document-folder" aria-hidden="true">
          <div className="organisation-document-folder-tab" />
          <div className="organisation-document-paper organisation-document-paper--back"><FiFileText /></div>
          <div className="organisation-document-paper organisation-document-paper--front"><FiFileText /></div>
          <div className="organisation-document-folder-pocket">
            <span>REQUIRED DOCUMENT</span>
          </div>
        </div>
      )}
      <div className="organisation-document-card-heading">
        <h3>{requirement.title}</h3>
        <span className={`organisation-document-status status-${requirement.status || 'missing'}`}><StatusIcon />{documentStatusLabels[requirement.status] || 'Missing'}</span>
      </div>
      <div className="organisation-document-file-info">
        <strong className="organisation-document-filename">{requirement.is_exempt ? 'GSTIN Not Applicable declaration' : document?.file_name || 'No document uploaded yet'}</strong>
        {hasFile && (
          <span>
            {[document.file_type?.replace('application/', '').replace('image/', '').toUpperCase(), formatDocumentSize(document.file_size)]
              .filter(Boolean)
              .join(' · ')}
            {document.uploaded_at && ` · ${new Date(document.uploaded_at).toLocaleDateString('en-IN')}`}
          </span>
        )}
        {requirement.is_exempt && requirement.exemption_reason && <span className="organisation-exemption-reason">Reason: {requirement.exemption_reason}</span>}
      </div>
      {requirement.status === 'rejected' && requirement.rejection_reason && (
        <div className="organisation-document-rejection"><strong>Admin rejection reason</strong><span>{requirement.rejection_reason}</span></div>
      )}
      {!document && <p className="organisation-document-missing"><FiAlertCircle /> {editable ? 'Upload this required document to complete your profile.' : 'Edit your profile to upload this required document.'}</p>}
      {exemptionOpen ? (
        <form className="organisation-document-exemption-form" onSubmit={submitExemption}>
          <label>
            <span>Why is GSTIN not applicable? (minimum 15 characters)</span>
            <textarea required minLength={15} rows={3} value={exemptionReason} onChange={(event) => setExemptionReason(event.target.value)} />
          </label>
          <div>
            <button type="button" className="organisation-secondary-action" onClick={() => setExemptionOpen(false)}>Cancel</button>
            <button type="submit" className="organisation-primary-action" disabled={busy}>{busy ? 'Submitting…' : 'Submit declaration'}</button>
          </div>
        </form>
      ) : (
        <div className="organisation-document-card-actions">
          {hasFile && (
            <button type="button" className="organisation-document-link" onClick={(event) => { event.stopPropagation(); onPreview(document); }}>
              <FiEye /> Preview
            </button>
          )}
          {hasFile && (
            <a className="organisation-document-link" href={apiFileUrl(document.download_url)} onClick={(event) => event.stopPropagation()} aria-label={`Download ${requirement.title}`}>
              <FiDownload /> Download
            </a>
          )}
          {editable && (
            <>
              <label className="organisation-document-upload-button" htmlFor={fileInputId} onClick={(event) => event.stopPropagation()}>
                <FiUpload /> {document ? 'Replace Document' : 'Upload Document'}
                <input
                  id={fileInputId}
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                  disabled={busy}
                  onChange={(event) => {
                    onUpload(requirement.document_type, event.target.files?.[0]);
                    event.target.value = '';
                  }}
                />
              </label>
              {requirement.document_type === 'gstin_document' && gstinExemptionAllowed && (!document || document.is_exempt) && (
                <button type="button" className="organisation-document-link" onClick={(event) => { event.stopPropagation(); setExemptionReason(document?.exemption_reason || ''); setExemptionOpen(true); }}>
                  {document?.is_exempt ? 'Update exemption' : 'GSTIN not applicable'}
                </button>
              )}
              {document && (
                deleteConfirmOpen ? (
                  <span className="organisation-document-delete-confirmation">
                    <span>Delete this document?</span>
                    <button type="button" className="organisation-document-link" disabled={busy} onClick={(event) => { event.stopPropagation(); setDeleteConfirmOpen(false); }}>Cancel</button>
                    <button
                      type="button"
                      className="organisation-document-delete-button"
                      disabled={busy}
                      onClick={(event) => {
                        event.stopPropagation();
                        onDelete(requirement.document_type).then((deleted) => {
                          if (deleted) setDeleteConfirmOpen(false);
                        });
                      }}
                    >
                      <FiTrash2 /> Delete
                    </button>
                  </span>
                ) : (
                  <button type="button" className="organisation-document-delete-button" disabled={busy} onClick={(event) => { event.stopPropagation(); setDeleteConfirmOpen(true); }}>
                    <FiTrash2 /> Delete Document
                  </button>
                )
              )}
            </>
          )}
          {uploadFeedback && (
            <div
              className={`organisation-document-upload-feedback is-${uploadFeedback.status}`}
              role={uploadFeedback.status === 'error' || uploadFeedback.status === 'warning' ? 'alert' : 'status'}
              aria-live="polite"
            >
              {uploadFeedback.status === 'success' && <FiCheckCircle />}
              {(uploadFeedback.status === 'error' || uploadFeedback.status === 'warning') && <FiAlertCircle />}
              {uploadFeedback.status === 'uploading' && <FiClock />}
              <span>{uploadFeedback.message || uploadStatusLabel}</span>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

export function OrganisationProfilePage() {
  const [saved, setSaved] = useState('');
  const [profile, setProfile] = useState(null);
  const [profileError, setProfileError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [saveError, setSaveError] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [documentBusy, setDocumentBusy] = useState('');
  const [documentFeedback, setDocumentFeedback] = useState({});
  const [showDocumentModal, setShowDocumentModal] = useState(false);
  const [previewDocument, setPreviewDocument] = useState(null);
  const [profileLogoPreview, setProfileLogoPreview] = useState('');
  const selectedLogoFileRef = useRef(null);
  const formRef = useRef(null);

  useEffect(() => {
    if (!profileLogoPreview) return undefined;
    return () => URL.revokeObjectURL(profileLogoPreview);
  }, [profileLogoPreview]);

  useEffect(() => {
    let active = true;
    organisationGet('/organisation/profile/')
      .then((data) => {
        if (active) setProfile(data);
      })
      .catch((error) => { if (active) setProfileError(error.response?.data?.detail || 'Could not load organisation profile.'); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (profile && window.location.hash === '#supporting-documents') {
      setIsEditing(true);
      document.getElementById('supporting-documents')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [profile]);

  async function refreshProfile() {
    const refreshedProfile = await organisationGet('/organisation/profile/');
    setProfile(refreshedProfile);
    return refreshedProfile;
  }

  function startProfileEditing() {
    setSaved('');
    setSaveError(false);
    setFieldErrors({});
    setProfileLogoPreview('');
    selectedLogoFileRef.current = null;
    setIsEditing(true);
    window.requestAnimationFrame(() => formRef.current?.querySelector('[name="organisation_name"]')?.focus());
  }

  async function saveProfile(event) {
    event.preventDefault();
    if (!formRef.current || !profile || isSaving) return;

    setSaved('');
    setSaveError(false);
    setFieldErrors({});
    const formData = new FormData(formRef.current);
    const editableFields = [
      'organisation_name',
      'organisation_type',
      'registration_number',
      'pan',
      'gstin',
      'registered_address',
      'state',
      'district',
      'pin_code',
      'authorised_representative',
      'designation',
      'official_email',
      'mobile_number',
    ];
    const changes = Object.fromEntries(
      editableFields
        .map((field) => [field, String(formData.get(field) ?? '')])
        .filter(([field, value]) => value !== String(profile[field] ?? '')),
    );
    const logoFile = selectedLogoFileRef.current;
    const hasLogo = Boolean(logoFile && logoFile.size > 0);

    if (Object.keys(changes).length === 0 && !hasLogo) {
      setSaved('No changes were made. You are still editing; update a field or choose an image before saving.');
      setSaveError(false);
      return;
    }

    setIsSaving(true);
    let profileDetailsSaved = false;
    let logoSaved = false;
    let savedProfile = profile;
    try {
      if (Object.keys(changes).length > 0) {
        savedProfile = await organisationWrite('patch', '/organisation/profile/', changes);
        profileDetailsSaved = true;
      }
      if (hasLogo) {
        const logoForm = new FormData();
        logoForm.append('logo', logoFile);
        savedProfile = await organisationUpload('/organisation/profile/logo/', logoForm);
        logoSaved = true;
      }
      try {
        const refreshedProfile = await organisationGet('/organisation/profile/');
        setProfile(refreshedProfile);
        window.dispatchEvent(new CustomEvent('organisation-profile-updated', { detail: refreshedProfile }));
        setProfileLogoPreview('');
        selectedLogoFileRef.current = null;
        setSaved('Profile changes saved successfully.');
        setSaveError(false);
      } catch {
        setProfile(savedProfile);
        window.dispatchEvent(new CustomEvent('organisation-profile-updated', { detail: savedProfile }));
        setProfileLogoPreview('');
        selectedLogoFileRef.current = null;
        setSaved('Changes were saved, but the refreshed profile could not be loaded. Reload to confirm.');
        setSaveError(true);
      }
      setIsEditing(false);
    } catch (error) {
      const responseData = error.response?.data;
      if (responseData && typeof responseData === 'object') {
        const knownFields = [
          'organisation_name',
          'organisation_type',
          'registration_number',
          'pan',
          'gstin',
          'registered_address',
          'state',
          'district',
          'pin_code',
          'authorised_representative',
          'designation',
          'official_email',
          'mobile_number',
        ];
        setFieldErrors(Object.fromEntries(
          knownFields
            .filter((field) => responseData[field])
            .map((field) => [field, Array.isArray(responseData[field]) ? responseData[field].join(' ') : responseData[field]]),
        ));
      }
      const detail = responseData?.detail || responseData?.logo
        || responseData?.non_field_errors?.join?.(' ');
      if (profileDetailsSaved || logoSaved) {
        setProfile(savedProfile);
        window.dispatchEvent(new CustomEvent('organisation-profile-updated', { detail: savedProfile }));
        setSaved(profileDetailsSaved
          ? `Profile details were saved, but the profile image was not: ${typeof detail === 'string' ? detail : 'Please retry the image upload.'}`
          : `Profile image was saved, but profile details were not: ${typeof detail === 'string' ? detail : 'Please review the highlighted fields.'}`);
      } else if (hasLogo) {
        setSaved(`Profile image was not saved: ${typeof detail === 'string' ? detail : 'Please choose a valid PNG or JPG image.'}`);
      } else {
        setSaved(typeof detail === 'string' ? detail : 'Could not save organisation profile. Please review the highlighted fields.');
      }
      setSaveError(true);
    } finally {
      setIsSaving(false);
    }
  }

  async function uploadProfileDocument(documentType, file) {
    if (!file || documentBusy) return;
    setDocumentBusy(documentType);
    setDocumentFeedback((current) => ({
      ...current,
      [documentType]: { status: 'uploading', message: 'Uploading document…' },
    }));
    setSaved('');
    setSaveError(false);
    const form = new FormData();
    form.append('document_type', documentType);
    form.append('file', file);
    let uploadSaved = false;
    try {
      const currentDocument = profile?.documents?.find((item) => item.document_type === documentType);
      const path = currentDocument
        ? `/organisation/profile/documents/${currentDocument.id}/`
        : '/organisation/profile/documents/';
      await organisationUpload(path, form, currentDocument ? 'patch' : 'post');
      uploadSaved = true;
      await refreshProfile();
      setDocumentFeedback((current) => ({
        ...current,
        [documentType]: { status: 'success', message: 'Upload successful. Document is saved.' },
      }));
      setSaved('Document uploaded. Its verification status is shown on the card.');
      setSaveError(false);
      return true;
    } catch (error) {
      if (uploadSaved) {
        setDocumentFeedback((current) => ({
          ...current,
          [documentType]: { status: 'warning', message: 'Uploaded, but card status did not refresh. Reload to confirm.' },
        }));
        setSaved('Document was uploaded, but the profile could not refresh. Reload the page to confirm its status.');
        setSaveError(true);
        return false;
      }
      const detail = error.response?.data?.detail
        || error.response?.data?.file
        || error.response?.data?.document_type;
      const errorMessage = typeof detail === 'string' ? detail : 'Could not upload supporting document.';
      setDocumentFeedback((current) => ({
        ...current,
        [documentType]: { status: 'error', message: errorMessage },
      }));
      setSaved(errorMessage);
      setSaveError(true);
      return false;
    } finally {
      setDocumentBusy('');
    }
  }

  async function deleteProfileDocument(documentType) {
    if (documentBusy) return false;
    const currentDocument = profile?.documents?.find((item) => item.document_type === documentType);
    if (!currentDocument) return false;
    setDocumentBusy(documentType);
    setDocumentFeedback((current) => ({
      ...current,
      [documentType]: { status: 'uploading', message: 'Deleting document…' },
    }));
    setSaved('');
    setSaveError(false);
    try {
      await organisationWrite('delete', `/organisation/profile/documents/${currentDocument.id}/`);
      await refreshProfile();
      setDocumentFeedback((current) => ({
        ...current,
        [documentType]: { status: 'success', message: 'Document and stored file deleted.' },
      }));
      setSaved('Supporting document deleted.');
      return true;
    } catch (error) {
      const detail = error.response?.data?.detail;
      const errorMessage = typeof detail === 'string' ? detail : 'Could not delete supporting document.';
      setDocumentFeedback((current) => ({
        ...current,
        [documentType]: { status: 'error', message: errorMessage },
      }));
      setSaved(errorMessage);
      setSaveError(true);
      return false;
    } finally {
      setDocumentBusy('');
    }
  }

  async function submitGstinExemption(documentType, reason) {
    if (documentBusy) return;
    setDocumentBusy(documentType);
    setSaved('');
    setSaveError(false);
    const currentDocument = profile?.documents?.find((item) => item.document_type === documentType);
    const payload = {
      document_type: documentType,
      is_exempt: true,
      exemption_reason: reason,
    };
    let declarationSaved = false;
    try {
      if (currentDocument) {
        await organisationWrite('patch', `/organisation/profile/documents/${currentDocument.id}/`, payload);
      } else {
        await organisationWrite('post', '/organisation/profile/documents/', payload);
      }
      declarationSaved = true;
      await refreshProfile();
      setSaved('GSTIN declaration submitted for Admin verification.');
      return true;
    } catch (error) {
      if (declarationSaved) {
        setSaved('GSTIN declaration was submitted, but the profile could not refresh. Reload the page to confirm its status.');
        setSaveError(true);
        return false;
      }
      const detail = error.response?.data?.detail || error.response?.data?.exemption_reason;
      setSaved(typeof detail === 'string' ? detail : 'Could not submit the GSTIN declaration.');
      setSaveError(true);
      return false;
    } finally {
      setDocumentBusy('');
    }
  }

  function openDocumentUpload() {
    setShowDocumentModal(false);
    window.setTimeout(() => {
      setIsEditing(true);
      document.getElementById('supporting-documents')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      document.getElementById('document-registration_certificate')?.focus?.();
    }, 0);
  }

  function completeProfile() {
    if (profile?.profile_complete) {
      setSaved('Your profile details and mandatory supporting documents are complete.');
      setSaveError(false);
    } else if (profile?.documents_complete) {
      startProfileEditing();
      setSaved('Complete the remaining organisation profile details, then save them.');
      setSaveError(false);
    } else {
      setShowDocumentModal(true);
    }
  }

  const profileFields = [
    ['Organisation name', 'organisation_name'],
    ['Organisation type', 'organisation_type'],
    ['Registration number', 'registration_number'],
    ['PAN', 'pan'],
    ['GSTIN', 'gstin'],
    ['Registered address', 'registered_address'],
    ['State', 'state'],
    ['District', 'district'],
    ['PIN code', 'pin_code'],
    ['Authorised representative', 'authorised_representative'],
    ['Designation', 'designation'],
    ['Official email', 'official_email'],
    ['Mobile number', 'mobile_number'],
  ];

  return (
    <div className="organisation-page">
      <PageHeader
        section="Organisation"
        title="Organisation Profile"
        description="Maintain organisation, representative and supporting registration details."
        action={profile && !isEditing
          ? <div className="organisation-profile-actions">
            {!profile.profile_complete && <button className="organisation-secondary-action" type="button" onClick={completeProfile}>Complete Profile</button>}
            <button className="organisation-primary-action" type="button" onClick={startProfileEditing}>Edit Profile</button>
          </div>
          : isEditing
            ? <div className="organisation-profile-actions">
              <button className="organisation-secondary-action" type="button" disabled={isSaving} onClick={() => { setFieldErrors({}); setSaved(''); setSaveError(false); setProfileLogoPreview(''); selectedLogoFileRef.current = null; setIsEditing(false); }}>Cancel</button>
              <button className="organisation-primary-action" type="submit" form="organisation-profile-form" disabled={isSaving}>{isSaving ? 'Saving…' : 'Save Changes'}</button>
            </div>
            : null}
      />
      {saved && <div className={`organisation-save-note${saveError ? ' organisation-save-note--error' : ''}`} role={saveError ? 'alert' : 'status'}>{saved}</div>}
      {profileError && <div className="organisation-save-note organisation-save-note--error" role="alert">{profileError}</div>}
      <div className="organisation-profile-layout">
        <aside className="organisation-panel organisation-profile-summary">
          <ProfileAvatar
            imageKey={profile?.logo_url || ''}
            imageUrl={profileLogoPreview}
            imageVersion={profile?.updated_at || ''}
            loadImage={organisationDownload}
            name={profile?.organisation_name || 'Organisation'}
            className="organisation-profile-logo"
            fallback={(profile?.organisation_name || 'O').split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase()}
          />
          {isEditing && (
            <label className="organisation-profile-logo-upload">
              <FiUpload /> {profileLogoPreview ? 'Change image' : profile?.logo_url ? 'Change profile image' : 'Upload profile image'}
              <input
                type="file"
                accept=".png,.jpg,.jpeg,image/png,image/jpeg"
                disabled={isSaving}
                onChange={(event) => {
                  const image = event.target.files?.[0];
                  if (image) {
                    selectedLogoFileRef.current = image;
                    setProfileLogoPreview(URL.createObjectURL(image));
                  }
                  event.target.value = '';
                }}
              />
            </label>
          )}
          <h2>{profile?.organisation_name || 'Organisation'}</h2>
          <p>{profile?.organisation_type?.replaceAll('_', ' ') || 'Organisation Profile'}</p>
          <span className="organisation-status status-review">Verification: {profile?.verification_status || 'Pending'}</span>
          <div className="organisation-profile-completion"><strong>{profile?.completion_percentage ?? 0}%</strong><span>Overall profile completion</span></div>
          {profile && <div className={`organisation-profile-completion-state${profile.profile_complete ? ' is-complete' : ''}`}><FiShield /><span>{profile.profile_complete ? 'Profile complete · Verification remains separate' : 'Profile incomplete'}</span></div>}
        </aside>
        {profile ? (
          isEditing ? (
            <form id="organisation-profile-form" ref={formRef} className="organisation-profile-content" onSubmit={saveProfile}>
              <fieldset className="organisation-profile-fieldset" disabled={isSaving}>
                <Panel title="Basic and Classification Information">
                  <div className="organisation-form-grid organisation-form-grid--panel">
                    <label className="organisation-field organisation-field--wide"><span>Organisation name</span><input name="organisation_name" required defaultValue={profile.organisation_name || ''} aria-invalid={Boolean(fieldErrors.organisation_name)} />{fieldErrors.organisation_name && <small className="organisation-field-error">{fieldErrors.organisation_name}</small>}</label>
                    <label className="organisation-field"><span>Organisation type</span><select name="organisation_type" required defaultValue={profile.organisation_type || 'other'} aria-invalid={Boolean(fieldErrors.organisation_type)}><option value="rwa">RWA / Housing Society</option><option value="government">Government Department</option><option value="educational">Educational Institution</option><option value="commercial">Commercial / Private Organisation</option><option value="other">Other Eligible Institution</option></select>{fieldErrors.organisation_type && <small className="organisation-field-error">{fieldErrors.organisation_type}</small>}</label>
                    <label className="organisation-field"><span>Registration number</span><input name="registration_number" defaultValue={profile.registration_number || ''} aria-invalid={Boolean(fieldErrors.registration_number)} />{fieldErrors.registration_number && <small className="organisation-field-error">{fieldErrors.registration_number}</small>}</label>
                    <label className="organisation-field"><span>PAN</span><input name="pan" defaultValue={profile.pan || ''} aria-invalid={Boolean(fieldErrors.pan)} />{fieldErrors.pan && <small className="organisation-field-error">{fieldErrors.pan}</small>}</label>
                    <label className="organisation-field"><span>GSTIN, if applicable</span><input name="gstin" defaultValue={profile.gstin || ''} aria-invalid={Boolean(fieldErrors.gstin)} />{fieldErrors.gstin && <small className="organisation-field-error">{fieldErrors.gstin}</small>}</label>
                  </div>
                </Panel>
                <Panel title="Address and Authorised Representative">
                  <div className="organisation-form-grid organisation-form-grid--panel">
                    <label className="organisation-field organisation-field--wide"><span>Registered address</span><textarea name="registered_address" rows="3" defaultValue={profile.registered_address || ''} aria-invalid={Boolean(fieldErrors.registered_address)} />{fieldErrors.registered_address && <small className="organisation-field-error">{fieldErrors.registered_address}</small>}</label>
                    <label className="organisation-field"><span>State</span><input name="state" defaultValue={profile.state || ''} aria-invalid={Boolean(fieldErrors.state)} />{fieldErrors.state && <small className="organisation-field-error">{fieldErrors.state}</small>}</label>
                    <label className="organisation-field"><span>District</span><input name="district" defaultValue={profile.district || ''} aria-invalid={Boolean(fieldErrors.district)} />{fieldErrors.district && <small className="organisation-field-error">{fieldErrors.district}</small>}</label>
                    <label className="organisation-field"><span>PIN code</span><input name="pin_code" defaultValue={profile.pin_code || ''} aria-invalid={Boolean(fieldErrors.pin_code)} />{fieldErrors.pin_code && <small className="organisation-field-error">{fieldErrors.pin_code}</small>}</label>
                    <label className="organisation-field"><span>Authorised representative</span><input name="authorised_representative" defaultValue={profile.authorised_representative || ''} aria-invalid={Boolean(fieldErrors.authorised_representative)} />{fieldErrors.authorised_representative && <small className="organisation-field-error">{fieldErrors.authorised_representative}</small>}</label>
                    <label className="organisation-field"><span>Designation</span><input name="designation" defaultValue={profile.designation || ''} aria-invalid={Boolean(fieldErrors.designation)} />{fieldErrors.designation && <small className="organisation-field-error">{fieldErrors.designation}</small>}</label>
                    <label className="organisation-field"><span>Official email</span><input name="official_email" type="email" defaultValue={profile.official_email || ''} aria-invalid={Boolean(fieldErrors.official_email)} />{fieldErrors.official_email && <small className="organisation-field-error">{fieldErrors.official_email}</small>}</label>
                    <label className="organisation-field"><span>Mobile number</span><input name="mobile_number" type="tel" defaultValue={profile.mobile_number || ''} aria-invalid={Boolean(fieldErrors.mobile_number)} />{fieldErrors.mobile_number && <small className="organisation-field-error">{fieldErrors.mobile_number}</small>}</label>
                  </div>
                </Panel>
              </fieldset>
            </form>
          ) : (
            <div className="organisation-profile-content">
              <Panel title="Basic and Classification Information">
                <dl className="organisation-profile-details">
                  {profileFields.map(([label, field]) => (
                    <div key={field}><dt>{label}</dt><dd>{profile[field]?.replaceAll('_', ' ') || 'Not provided'}</dd></div>
                  ))}
                </dl>
              </Panel>
            </div>
          )
        ) : (
          <div className="organisation-panel organisation-profile-loading" role="status">{profileError ? 'Profile details could not be loaded.' : 'Loading organisation profile…'}</div>
        )}
      </div>
      {profile && (
        <section id="supporting-documents" className="organisation-profile-documents-section">
          <Panel
            title="Supporting Documents"
            action={<span className="organisation-documents-count">{profile.required_documents?.filter((item) => item.is_complete).length || 0} of {profile.required_documents?.length || 4} requirements complete</span>}
          >
            <div className="organisation-profile-completion-grid">
              <div><span>Profile details</span><strong>{profile.profile_details_completion}%</strong><progress value={profile.profile_details_completion} max="100" /></div>
              <div><span>Supporting documents</span><strong>{profile.required_documents?.filter((item) => item.is_complete).length || 0} of {profile.required_documents?.length || 4} uploaded</strong><progress value={profile.supporting_documents_completion} max="100" /></div>
              <div><span>Overall completion</span><strong>{profile.completion_percentage}%</strong><progress value={profile.completion_percentage} max="100" /></div>
            </div>
            <div className="organisation-document-grid">
              {profile.required_documents?.map((requirement) => (
                <OrganisationDocumentCard
                  key={requirement.document_type}
                  requirement={requirement}
                  document={profile.documents?.find((item) => item.document_type === requirement.document_type)}
                  busy={documentBusy === requirement.document_type}
                  editable={isEditing}
                  onUpload={uploadProfileDocument}
                  onDelete={deleteProfileDocument}
                  uploadFeedback={documentFeedback[requirement.document_type]}
                  onExemption={submitGstinExemption}
                  gstinExemptionAllowed={profile.gstin_exemption_allowed}
                  onPreview={setPreviewDocument}
                />
              ))}
            </div>
          </Panel>
        </section>
      )}
      {showDocumentModal && profile && (
        <MandatoryDocumentsModal
          requiredDocuments={profile.required_documents || []}
          onClose={() => setShowDocumentModal(false)}
          onUploadNow={openDocumentUpload}
        />
      )}
      {previewDocument && (
        <div className="organisation-document-viewer-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setPreviewDocument(null);
        }}>
          <section className="organisation-document-viewer" role="dialog" aria-modal="true" aria-labelledby="document-preview-title">
            <header className="organisation-document-viewer-header">
              <div><span>Supporting document</span><strong id="document-preview-title">{previewDocument.file_name}</strong></div>
              <div>
                {previewDocument.download_url && <a className="organisation-document-link" href={apiFileUrl(previewDocument.download_url)}><FiDownload /> Download</a>}
                <button type="button" className="organisation-dialog-close" onClick={() => setPreviewDocument(null)} aria-label="Close document preview"><FiX /></button>
              </div>
            </header>
            <div className="organisation-document-viewer-canvas">
              {previewDocument.file_type === 'application/pdf'
                ? <iframe title={`Preview ${previewDocument.file_name}`} src={apiFileUrl(previewDocument.preview_url)} />
                : previewDocument.file_type?.startsWith('image/')
                  ? <img src={apiFileUrl(previewDocument.preview_url)} alt={previewDocument.file_name} />
                  : <div className="organisation-document-viewer-unsupported"><FiFileText /><strong>Preview not available</strong><span>Download the file to view this document.</span></div>}
            </div>
            <footer className="organisation-document-viewer-caption">
              <strong>{previewDocument.title}</strong>
              <span>{previewDocument.file_name}</span>
            </footer>
          </section>
        </div>
      )}
    </div>
  );
}

export function AccountSettingsPage() {
  const { user } = useAuth();
  const [profileEmail, setProfileEmail] = useState('');
  const [mobileNumber, setMobileNumber] = useState('');
  const [profileInfoLoading, setProfileInfoLoading] = useState(true);
  const [profileInfoError, setProfileInfoError] = useState('');
  const [passwordMessage, setPasswordMessage] = useState('');
  const [passwordError, setPasswordError] = useState(false);
  const [passwordBusy, setPasswordBusy] = useState(false);

  useEffect(() => {
    let active = true;
    organisationGet('/organisation/profile/')
      .then((profile) => {
        if (active) {
          setProfileEmail(profile.official_email || '');
          setMobileNumber(profile.mobile_number || '');
          setProfileInfoLoading(false);
        }
      })
      .catch((error) => {
        if (active) {
          setProfileInfoError(error.response?.data?.detail || 'Could not load Organisation contact details.');
          setProfileInfoLoading(false);
        }
      });
    return () => { active = false; };
  }, []);

  async function changePassword(event) {
    event.preventDefault();
    if (passwordBusy) return;
    const form = event.currentTarget;
    const formData = new FormData(form);
    const currentPassword = String(formData.get('current_password') || '');
    const newPassword = String(formData.get('new_password') || '');
    const confirmPassword = String(formData.get('confirm_password') || '');
    setPasswordMessage('');
    setPasswordError(false);
    if (newPassword !== confirmPassword) {
      setPasswordMessage('New password and confirmation do not match.');
      setPasswordError(true);
      return;
    }

    setPasswordBusy(true);
    try {
      await organisationWrite('post', '/auth/change-password/', {
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      form.reset();
      setPasswordMessage('Password updated successfully.');
    } catch (error) {
      const detail = error.response?.data?.detail;
      setPasswordMessage(typeof detail === 'string' ? detail : 'Could not update password. Please try again.');
      setPasswordError(true);
    } finally {
      setPasswordBusy(false);
    }
  }

  const registeredEmail = user?.email || profileEmail;

  return (
    <div className="organisation-page">
      <PageHeader section="Organisation" title="Account Settings" description="Review account preferences. Authentication credentials are managed by the existing login system." />
      <div className="organisation-settings-grid">
        <Panel title="Account Information">
          <div className="organisation-form-grid organisation-form-grid--panel">
            <label className="organisation-field"><span>Registered email</span><input type="email" value={registeredEmail} readOnly placeholder="Loading account email…" autoComplete="email" /></label>
            <label className="organisation-field"><span>Mobile number</span><input type="tel" value={mobileNumber} readOnly placeholder={profileInfoLoading ? 'Loading mobile number…' : 'Not provided in Organisation Profile'} autoComplete="tel" /></label>
            {profileInfoError && <p className="organisation-field-error" role="alert">{profileInfoError}</p>}
          </div>
        </Panel>
        <Panel title="Change Password">
          <form onSubmit={changePassword}>
            <div className="organisation-form-grid organisation-form-grid--panel">
              <label className="organisation-field organisation-field--wide"><span>Current password</span><input type="password" name="current_password" required autoComplete="current-password" disabled={passwordBusy} /></label>
              <label className="organisation-field organisation-field--wide"><span>New password</span><input type="password" name="new_password" required autoComplete="new-password" disabled={passwordBusy} /></label>
              <label className="organisation-field organisation-field--wide"><span>Confirm password</span><input type="password" name="confirm_password" required autoComplete="new-password" disabled={passwordBusy} /></label>
            </div>
            <button type="submit" className="organisation-primary-action organisation-inline-button" disabled={passwordBusy}>{passwordBusy ? 'Updating…' : 'Update Password'}</button>
            {passwordMessage && <p className={`organisation-save-note${passwordError ? ' organisation-save-note--error' : ''}`} role={passwordError ? 'alert' : 'status'}>{passwordMessage}</p>}
          </form>
        </Panel>
        <Panel title="Notification Preferences">
          {['Payment and verification updates', 'Tender approval and publication', 'Bid submission alerts', 'Clarification and deadline reminders'].map((item) => (
            <label className="organisation-toggle-row" key={item}><span>{item}</span><input type="checkbox" defaultChecked /></label>
          ))}
        </Panel>
      </div>
    </div>
  );
}

export function MyTendersPage() {
  const [filter, setFilter] = useState('All');
  const [liveRows, setLiveRows] = useState([]);
  const [loadError, setLoadError] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [selectedBOQ, setSelectedBOQ] = useState(null);
  const [selectedUploadedBOQ, setSelectedUploadedBOQ] = useState(null);
  const [boqSheet, setBoqSheet] = useState(null);
  const [boqLoading, setBoqLoading] = useState(false);
  const [boqLoadError, setBoqLoadError] = useState('');
  const [boqDownloadError, setBoqDownloadError] = useState('');
  const [boqDownloading, setBoqDownloading] = useState(false);
  const statusLabels = {
    draft: 'Draft',
    awaiting_payment: 'Payment Pending',
    payment_submitted: 'Proof Submitted',
    payment_verification_pending: 'Verification Pending',
    payment_approved: 'Payment Approved',
    payment_rejected: 'Payment Rejected',
    resubmission_required: 'Resubmission Required',
    awaiting_publication_approval: 'Publication Approval Pending',
    published: 'Published',
    active: 'Active',
    closed: 'Closed',
    awarded: 'Awarded',
    cancelled: 'Cancelled',
  };
  useEffect(() => {
    let active = true;
    organisationGet('/organisation/tenders/')
      .then((tenders) => { if (active) setLiveRows(tenders); })
      .catch((error) => { if (active) setLoadError(error.response?.data?.detail || 'Could not load tenders.'); })
      .finally(() => { if (active) setIsLoading(false); });
    return () => { active = false; };
  }, []);
  async function openInteractiveBOQ(tender) {
    setSelectedUploadedBOQ(null);
    setSelectedBOQ(tender);
    setBoqSheet(null);
    setBoqLoading(true);
    setBoqLoadError('');
    setBoqDownloadError('');
    try {
      const response = await organisationGet(`/organisation/tenders/${tender.id}/boq/`);
      setBoqSheet(response.boq);
    } catch (error) {
      setBoqLoadError(error.response?.data?.detail || 'Could not load the generated BOQ workbook.');
    } finally {
      setBoqLoading(false);
    }
  }
  async function openBOQ(tender) {
    const uploadedBoq = findBoqAttachment(tender.attachments || []);
    if (uploadedBoq) {
      setSelectedBOQ(null);
      setSelectedUploadedBOQ({ tender, attachment: uploadedBoq });
      return;
    }
    await openInteractiveBOQ(tender);
  }
  const loadUploadedBOQ = useCallback(() => {
    if (!selectedUploadedBOQ) return Promise.resolve(new Blob());
    return organisationDownload(
      `/organisation/tenders/${selectedUploadedBOQ.tender.id}/document/?attachment_id=${selectedUploadedBOQ.attachment.id}`,
    );
  }, [selectedUploadedBOQ]);
  async function downloadSelectedBOQ() {
    if (!selectedBOQ) return;
    setBoqDownloading(true);
    setBoqDownloadError('');
    try {
      const file = await organisationDownload(`/organisation/tenders/${selectedBOQ.id}/boq/download/`);
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${selectedBOQ.tender_reference || selectedBOQ.id}-BOQ.xlsx`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setBoqDownloadError(error.response?.data?.detail || 'Could not download the BOQ. Please try again.');
    } finally {
      setBoqDownloading(false);
    }
  }
  const filters = ['All', 'Draft', 'Payment Pending', 'Verification Pending', 'Approved', 'Payment Rejected', 'Resubmission Required', 'Published', 'Active', 'Closed', 'Awarded', 'Cancelled'];
  const rows = liveRows.filter((tender) => (
    filter === 'All'
    || String(statusLabels[tender.status] || tender.status || '').toLowerCase().includes(filter.toLowerCase())
  ));
  return (
    <div className="organisation-page organisation-page--my-tenders">
      <PageHeader section="Tender Management" title="My Tenders" description="Tender records from your Organisation workspace." action={<Link className="organisation-primary-action" to="/organisation/tenders/create">Create New Tender</Link>} />
      {loadError && <div className="organisation-save-note" role="alert">{loadError}</div>}
      <section className="organisation-tender-filters" aria-label="Filter tenders by status">
        <div className="organisation-tender-filters-heading">
          <div><FiFilter aria-hidden="true" /><strong>Filter by status</strong></div>
          <span>{isLoading ? 'Loading tenders…' : loadError ? 'Tenders unavailable' : `${rows.length} of ${liveRows.length} tenders`}</span>
        </div>
        <div className="organisation-tender-filter-options" role="group" aria-label="Tender statuses">
          {filters.map((item) => (
            <button
              type="button"
              className={filter === item ? 'active' : ''}
              aria-pressed={filter === item}
              key={item}
              onClick={() => setFilter(item)}
            >
              {item}
            </button>
          ))}
        </div>
      </section>
      <div className="organisation-tender-list-heading">
        <h2>{filter} Tenders</h2>
        <span>{rows.length} {rows.length === 1 ? 'tender' : 'tenders'}</span>
      </div>
      {isLoading ? (
        <p className="organisation-tenders-loading" role="status">Loading tenders…</p>
      ) : rows.length ? (
        <div className="organisation-tender-card-grid">
          {rows.map((tender) => {
            const statusLabel = statusLabels[tender.status]
              || String(tender.status || 'Unknown').replaceAll('_', ' ');
            const canPay = ['awaiting_payment', 'payment_rejected', 'resubmission_required'].includes(tender.status);
            const actionLabel = tender.status === 'awaiting_payment' ? 'View fee status' : 'Resubmit Proof';
            const attachments = tender.attachments || [];
            const nitAttachment = findNitAttachment(attachments);
            const uploadedBoq = findBoqAttachment(attachments);
            const viewPdfTarget = nitAttachment
              ? `/organisation/tenders/${tender.id}/document?doc=nit`
              : `/organisation/tenders/${tender.id}/print`;
            return (
              <article
                className="organisation-tender-card"
                key={tender.id}
              >
                <div className="organisation-tender-card-banner">
                  <span className="organisation-tender-card-icon"><FiFileText aria-hidden="true" /></span>
                  <span className="organisation-tender-reference">{tender.tender_reference || 'Reference unavailable'}</span>
                </div>
                <div className="organisation-tender-card-status">
                  <span className={`organisation-status ${tender.status === 'payment_approved' || tender.status === 'published' || tender.status === 'active' ? 'status-approved' : 'status-review'}`}>
                    {statusLabel}
                  </span>
                </div>
                <div className="organisation-tender-card-title">
                  <h3>{tender.tender_title || 'Untitled tender'}</h3>
                  <p>{tender.work_category || 'Category not specified'}</p>
                </div>
                <div className="organisation-tender-card-details">
                  <div><span>Tender type</span><strong>{tender.tender_type || 'Not specified'}</strong></div>
                  <div><span>Project location</span><strong>{tender.project_location || 'Not specified'}</strong></div>
                  <div><span>Created</span><strong>{tender.created_at?.slice(0, 10) || 'Not available'}</strong></div>
                  <div><span>Submission deadline</span><strong>{tender.bid_submission_deadline?.slice(0, 10) || 'Not set'}</strong></div>
                </div>
                {tender.status === 'cancelled' && (
                  <p className="organisation-save-note" role="status">Cancelled by Admin. This tender and its related records are read-only.</p>
                )}
                <div className="organisation-tender-card-actions">
                  <div className="organisation-tender-document-actions">
                    <Link className="organisation-secondary-action" to={viewPdfTarget}>
                      <FiEye aria-hidden="true" /> View PDF
                    </Link>
                    <Link className="organisation-secondary-action" to={`/organisation/tenders/${tender.id}/document?doc=tender_document`}>
                      <FiFileText aria-hidden="true" /> Tender Document
                    </Link>
                    {(uploadedBoq || tender.boq) && (
                      <button
                        type="button"
                        className="organisation-secondary-action organisation-tender-boq-button"
                        onClick={() => openBOQ(tender)}
                      >
                        <FiFileText aria-hidden="true" /> BOQ
                      </button>
                    )}
                  </div>
                  {canPay && (
                    <Link className="organisation-primary-action" to={`/organisation/payment?tender=${tender.id}`}>
                      <FiBriefcase aria-hidden="true" /> {actionLabel}
                    </Link>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="organisation-tender-empty-state">
          <FiFileText aria-hidden="true" />
          <strong>{loadError ? 'Tenders unavailable' : liveRows.length ? `No ${filter.toLowerCase()} tenders` : 'No tenders yet'}</strong>
          <span>{loadError ? 'Refresh the page to try loading your tenders again.' : liveRows.length ? 'Try another status filter.' : 'Create your first tender to start the payment and approval process.'}</span>
          {!liveRows.length && !loadError && <Link className="organisation-primary-action" to="/organisation/tenders/create">Create New Tender</Link>}
        </div>
      )}
      {selectedUploadedBOQ && (
        <UploadedBOQModal
          tender={selectedUploadedBOQ.tender}
          attachment={selectedUploadedBOQ.attachment}
          loadBlob={loadUploadedBOQ}
          onClose={() => setSelectedUploadedBOQ(null)}
        />
      )}
      {selectedBOQ && (
        <BOQSheet
          tender={selectedBOQ}
          boq={boqSheet}
          loading={boqLoading}
          loadError={boqLoadError}
          onClose={() => {
            setSelectedBOQ(null);
            setBoqSheet(null);
          }}
          onDownload={downloadSelectedBOQ}
          downloading={boqDownloading}
          downloadError={boqDownloadError}
        />
      )}
    </div>
  );
}

export function PaymentVerificationPage() {
  const [searchParams] = useSearchParams();
  const requestedTenderId = searchParams.get('tender') || '';
  const [utr, setUtr] = useState('');
  const [proof, setProof] = useState('');
  const [proofFile, setProofFile] = useState(null);
  const [receiptFile, setReceiptFile] = useState(null);
  const [paymentDate, setPaymentDate] = useState('');
  const [paidAmount, setPaidAmount] = useState('');
  const [chargeAmount, setChargeAmount] = useState('');
  const [paymentMethod, setPaymentMethod] = useState('');
  const [paymentConfiguration, setPaymentConfiguration] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const [isOpeningPayment, setIsOpeningPayment] = useState(false);
  const [isRefreshingQr, setIsRefreshingQr] = useState(false);
  const [showPaymentForm, setShowPaymentForm] = useState(false);
  const [selectedTender, setSelectedTender] = useState(null);
  const [tenders, setTenders] = useState([]);
  const [submittedTenderReference, setSubmittedTenderReference] = useState('');
  const [paymentError, setPaymentError] = useState('');
  const [qrError, setQrError] = useState('');
  const qrRefreshAttempts = useRef(0);
  useEffect(() => {
    let active = true;
    async function loadPayableTenders() {
      setIsLoading(true);
      setPaymentError('');
      try {
        const rows = await organisationGet('/organisation/tenders/');
        const paymentStatuses = [
          'awaiting_payment',
          'payment_rejected',
          'resubmission_required',
          'payment_verification_pending',
          'payment_approved',
          'published',
          'active',
          'closed',
          'awarded',
        ];
        const candidates = rows.filter((tender) => paymentStatuses.includes(tender.status));
        const tendersWithPayment = (await Promise.all(candidates.map(async (tender) => {
          try {
            return {
              ...tender,
              paymentDetails: await organisationGet(`/organisation/tenders/${tender.id}/payment/`),
            };
          } catch (error) {
            if (error.response?.status === 404) return null;
            throw error;
          }
        }))).filter(Boolean);
        if (!active) return;
        setTenders(tendersWithPayment);
        setSelectedTender(tendersWithPayment.find((tender) => String(tender.id) === requestedTenderId) || null);
      } catch (error) {
        if (active) setPaymentError(error.response?.data?.detail || 'Could not load pending tender payments.');
      } finally {
        if (active) setIsLoading(false);
      }
    }
    loadPayableTenders();
    return () => { active = false; };
  }, [requestedTenderId, refreshKey]);

  useEffect(() => {
    if (!selectedTender) return;
    const details = selectedTender.paymentDetails;
    setChargeAmount(details.charge_amount || '');
    setUtr(details.payment?.utr_reference || '');
    setPaymentDate(details.payment?.payment_date || '');
    setPaidAmount(details.charge_amount || '');
    const enabledMethods = details.payment_configuration?.enabled_methods || [];
    setPaymentMethod(enabledMethods.includes(details.payment?.payment_method)
      ? details.payment.payment_method
      : enabledMethods[0] || '');
    setPaymentConfiguration(details.payment_configuration || null);
    setProofFile(null);
    setReceiptFile(null);
    setProof('');
    setPaymentError('');
    setQrError('');
    qrRefreshAttempts.current = 0;
  }, [selectedTender]);

  async function openPaymentForm(tender) {
    setIsOpeningPayment(true);
    setPaymentError('');
    try {
      const paymentDetails = await organisationGet(`/organisation/tenders/${tender.id}/payment/`);
      setSelectedTender({ ...tender, paymentDetails });
      setShowPaymentForm(true);
    } catch (error) {
      setPaymentError(error.response?.data?.detail || 'Could not load current tender payment instructions.');
    } finally {
      setIsOpeningPayment(false);
    }
  }

  async function refreshUpiConfiguration() {
    if (!selectedTender) return;
    setIsRefreshingQr(true);
    setQrError('');
    try {
      const details = await organisationGet(`/organisation/tenders/${selectedTender.id}/payment/`);
      const configuration = details.payment_configuration || null;
      setPaymentConfiguration(configuration);
      if (!configuration?.upi_qr_url) {
        setQrError(configuration?.upi_qr_error || 'UPI QR is unavailable. Use the UPI ID above.');
      }
    } catch (error) {
      setQrError(error.response?.data?.detail || 'Could not refresh the UPI QR. Use the UPI ID above.');
    } finally {
      setIsRefreshingQr(false);
    }
  }

  function handleUpiQrError() {
    if (qrRefreshAttempts.current >= 1) {
      setQrError('UPI QR could not be loaded. Use the UPI ID above or contact Admin.');
      return;
    }
    qrRefreshAttempts.current += 1;
    refreshUpiConfiguration();
  }

  async function submitPaymentProof() {
    if (!selectedTender) {
      setPaymentError('Select a tender that is awaiting payment.');
      return;
    }
    if (!paymentMethod || !utr.trim() || !paymentDate || !paidAmount || !proofFile) {
      setPaymentError('Select a payment method, enter the transaction reference and payment date, and attach the payment screenshot.');
      return;
    }
    if (paidAmount !== chargeAmount) {
      setPaymentError(`The payment amount for this tender is ₹${chargeAmount}.`);
      return;
    }
    setIsSubmitting(true);
    const form = new FormData();
    form.append('payment_method', paymentMethod);
    form.append('utr_reference', utr.trim());
    form.append('payment_date', paymentDate);
    form.append('paid_amount', paidAmount);
    form.append('remarks', 'Payment proof submitted through Organisation workspace');
    form.append('payment_screenshot', proofFile);
    if (receiptFile) form.append('receipt', receiptFile);
    try {
      await organisationUpload(`/organisation/tenders/${selectedTender.id}/payment/`, form);
      setSubmittedTenderReference(selectedTender.tender_reference);
      setTenders((current) => current.map((tender) => (
        tender.id === selectedTender.id
          ? {
            ...tender,
            status: 'payment_verification_pending',
            paymentDetails: {
              ...tender.paymentDetails,
              tender_status: 'payment_verification_pending',
              payment: { ...tender.paymentDetails.payment, status: 'verification_pending', payment_method: paymentMethod },
            },
          }
          : tender
      )));
      setSelectedTender(null);
      setShowPaymentForm(false);
      setPaymentError('');
    } catch (error) {
      setPaymentError(error.response?.data?.detail || 'Could not submit payment proof.');
    } finally {
      setIsSubmitting(false);
    }
  }
  return (
    <div className="organisation-page organisation-page--payments">
      <PageHeader
        section="Tender Management"
        title="Payment & Verification"
        description="After Admin assigns your tender's publication fee, it appears here. Submit payment proof to complete publication."
        action={(
          <button
            type="button"
            className="organisation-secondary-action"
            onClick={() => setRefreshKey((current) => current + 1)}
            disabled={isLoading}
          >
            {isLoading ? 'Refreshing…' : 'Refresh payment status'}
          </button>
        )}
      />
      {paymentError && <div className="organisation-save-note" role="alert">{paymentError}</div>}
      {submittedTenderReference && (
        <div className="organisation-save-note" role="status">
          Payment proof for <strong>{submittedTenderReference}</strong> is submitted and awaiting Admin verification.
        </div>
      )}
      {!showPaymentForm && (
        <Panel title="Tender Payment Status">
          {isLoading ? <p className="organisation-empty-state">Loading tenders awaiting payment…</p> : (
            <>
              {requestedTenderId && !tenders.some((tender) => String(tender.id) === requestedTenderId) && (
                <p className="organisation-empty-state">No payment record was found for this tender.</p>
              )}
              {!requestedTenderId && !tenders.length && (
                <p className="organisation-empty-state">No tender payments yet. Submit a tender to see its payment here.</p>
              )}
              {(requestedTenderId ? tenders.filter((tender) => String(tender.id) === requestedTenderId) : tenders).map((tender) => {
                const payment = tender.paymentDetails.payment;
                const feeAssigned = tender.paymentDetails.fee_assigned;
                const statusLabel = !feeAssigned && payment.status === 'not_submitted'
                  ? 'Awaiting Admin fee assignment'
                  : payment.status === 'approved'
                  ? 'Payment Complete'
                  : payment.status === 'verification_pending'
                    ? 'Verification Pending'
                    : tender.status === 'payment_rejected'
                      ? 'Payment Rejected'
                      : tender.status === 'resubmission_required'
                        ? 'Resubmission Required'
                        : 'Payment Pending';
                return (
                  <article className="organisation-payment-card" key={tender.id}>
                    <div className="organisation-payment-card-details">
                      <div><span>Tender reference</span><strong>{tender.tender_reference}</strong></div>
                      <div><span>Tender</span><strong>{tender.tender_title}</strong></div>
                      <div>
                        <span>{payment.status === 'approved' ? 'Amount paid' : 'Publication fee'}</span>
                        <strong>{payment.status === 'approved'
                          ? `₹${payment.approved_charge_amount || tender.paymentDetails.charge_amount}`
                          : feeAssigned
                            ? `₹${tender.paymentDetails.charge_amount}`
                            : tender.paymentDetails.fee_error || 'Awaiting Admin assignment'}</strong>
                      </div>
                    </div>
                    <div className="organisation-payment-card-actions">
                      <div className="organisation-payment-card-status">
                        <span className={`organisation-status ${payment.status === 'approved' ? 'status-approved' : 'status-review'}`}>
                          {statusLabel}
                        </span>
                        {payment.payment_method && (
                          <span className="organisation-payment-method">
                            Method: {paymentMethodLabels[payment.payment_method] || payment.payment_method}
                          </span>
                        )}
                      </div>
                      {!feeAssigned && payment.status === 'not_submitted' && (
                        <p className="organisation-payment-fee-pending" role="status">
                          Admin will assign the publication fee and notify your Organisation before payment can be submitted.
                        </p>
                      )}
                      {feeAssigned && ['awaiting_payment', 'payment_rejected', 'resubmission_required'].includes(tender.status) && (
                        <button type="button" className="organisation-primary-action" onClick={() => openPaymentForm(tender)} disabled={isOpeningPayment}>
                          {isOpeningPayment ? 'Loading payment details…' : tender.status === 'awaiting_payment' ? 'Pay Now' : 'Resubmit Payment Proof'}
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </>
          )}
        </Panel>
      )}
      {showPaymentForm && selectedTender && (
        <>
          <div className="organisation-payment-layout">
            <Panel title="Tender Payment">
              <div className="organisation-charge-box"><span>Admin-assigned publication fee</span><strong>{chargeAmount ? `₹${chargeAmount}` : 'Fee unavailable'}</strong><small>Use this exact amount for the tender reference shown.</small></div>
              <div className="organisation-instructions"><strong>Payment instructions</strong><ol><li>Pay the amount shown for this tender.</li><li>Enter the transaction reference and payment date.</li><li>Attach payment proof for Admin verification. Approval publishes this tender.</li></ol></div>
              {['neft', 'bank_transfer'].includes(paymentMethod) && paymentConfiguration && (
                <div className="organisation-bank-details">
                  <h3>NEFT / Bank transfer details</h3>
                  {[
                    ['Account holder', PAYMENT_BENEFICIARY_NAME],
                    ['Bank', paymentConfiguration.bank_name],
                    ['Branch', paymentConfiguration.bank_branch],
                    ['Account number', paymentConfiguration.bank_account_number],
                    ['IFSC', paymentConfiguration.bank_ifsc],
                    ['MICR', paymentConfiguration.bank_micr],
                  ].filter(([, value]) => value).map(([label, value]) => (
                    <CopyableValue key={label} label={label} value={value} />
                  ))}
                </div>
              )}
              {paymentMethod === 'cheque' && paymentConfiguration?.enabled_methods?.includes('cheque') && (
                <div className="organisation-bank-details">
                  <h3>Cheque payment details</h3>
                  <CopyableValue label="Cheque payable to" value={PAYMENT_BENEFICIARY_NAME} />
                </div>
              )}
              {paymentMethod === 'upi' && paymentConfiguration && (
                <div className="organisation-upi-details">
                  <h3>UPI payment instructions</h3>
                  <CopyableValue label="UPI ID" value={paymentConfiguration.upi_id} />
                  {!paymentConfiguration.upi_id && <p>UPI ID: <strong>N/A</strong></p>}
                  {paymentConfiguration.upi_qr_url
                    ? <img
                        src={paymentConfiguration.upi_qr_url}
                        alt="Organisation UPI QR code"
                        onLoad={() => { qrRefreshAttempts.current = 0; setQrError(''); }}
                        onError={handleUpiQrError}
                      />
                    : <p>QR code: <strong>N/A</strong></p>}
                  {isRefreshingQr && <small role="status">Refreshing QR code…</small>}
                  {(qrError || paymentConfiguration.upi_qr_error) && (
                    <div className="organisation-upi-qr-error" role="status">
                      <span>{qrError || paymentConfiguration.upi_qr_error}</span>
                      <button type="button" className="organisation-secondary-action" onClick={() => { qrRefreshAttempts.current = 0; refreshUpiConfiguration(); }} disabled={isRefreshingQr}>
                        Refresh QR
                      </button>
                    </div>
                  )}
                </div>
              )}
            </Panel>
            <Panel title="Payment Proof Submission">
              <div className="organisation-form-grid organisation-form-grid--panel">
                <div className="organisation-field organisation-field--wide"><span>Tender reference</span><strong>{selectedTender.tender_reference} — {selectedTender.tender_title}</strong></div>
                <label className="organisation-field organisation-field--wide"><span>Payment method <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><select value={paymentMethod} onChange={(event) => { const method = event.target.value; setPaymentMethod(method); setQrError(''); if (method === 'upi') { qrRefreshAttempts.current = 0; refreshUpiConfiguration(); } }} required><option value="">Select payment method</option>{(paymentConfiguration?.enabled_methods || []).map((method) => <option value={method} key={method}>{paymentMethodLabels[method] || method}</option>)}</select></label>
                {paymentConfiguration && !paymentConfiguration.enabled_methods.length && (
                  <p className="organisation-field organisation-field--wide" role="alert">No payment methods are configured yet. Contact the administrator.</p>
                )}
                <label className="organisation-field organisation-field--wide"><span>UTR / transaction reference <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input value={utr} onChange={(event) => setUtr(event.target.value)} placeholder="Enter transaction reference" required /></label>
                <label className="organisation-field"><span>Payment date <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input type="date" value={paymentDate} onChange={(event) => setPaymentDate(event.target.value)} required /></label>
                <label className="organisation-field"><span>Amount paid (₹) <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input type="number" min="0.01" step="0.01" value={paidAmount} readOnly required /></label>
                <label className="organisation-upload-row organisation-field--wide"><span>Payment screenshot <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input type="file" accept="image/*,.pdf" required onChange={(event) => { setProof(event.target.files?.[0]?.name || ''); setProofFile(event.target.files?.[0] || null); }} /><b><FiUpload /> {proof || 'Choose file'}</b></label>
                <label className="organisation-upload-row organisation-field--wide"><span>Supporting receipt (optional)</span><input type="file" accept="image/*,.pdf" onChange={(event) => setReceiptFile(event.target.files?.[0] || null)} /><b><FiUpload /> {receiptFile?.name || 'Choose file'}</b></label>
              </div>
              <button type="button" className="organisation-primary-action organisation-inline-button" disabled={isSubmitting || !proofFile || !paymentDate || !utr.trim() || !paymentMethod || !chargeAmount} onClick={submitPaymentProof}>{isSubmitting ? 'Submitting…' : 'Submit for Verification'}</button>
              <button type="button" className="organisation-secondary-action organisation-inline-button" disabled={isSubmitting} onClick={() => { setSelectedTender(null); setShowPaymentForm(false); }}>Back to pending payments</button>
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}

export function PublicationStatusPage() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    organisationGet('/organisation/tenders/')
      .then(async (tenders) => {
        if (!tenders.length) return;
        const detail = await organisationGet(`/organisation/tenders/${tenders[0].id}/status/`);
        if (active) setStatus(detail);
      })
      .catch((requestError) => { if (active) setError(requestError.response?.data?.detail || 'Could not load publication status.'); });
    return () => { active = false; };
  }, []);
  const paymentLabels = {
    not_submitted: 'Not Submitted',
    submitted: 'Submitted',
    verification_pending: 'Pending',
    approved: 'Approved',
    rejected: 'Rejected',
    resubmission_required: 'Resubmission Required',
  };
  const tenderLabels = {
    awaiting_payment: 'Payment Pending',
    payment_submitted: 'Proof Submitted',
    payment_verification_pending: 'Verification Pending',
    payment_approved: 'Payment Approved',
    payment_rejected: 'Payment Rejected',
    resubmission_required: 'Resubmission Required',
    awaiting_publication_approval: 'Publication Review Pending',
    published: 'Published',
    active: 'Active',
    closed: 'Closed',
    awarded: 'Awarded',
    cancelled: 'Cancelled',
  };
  const isPublished = status?.publication_status === 'published';
  const isCancelled = status?.status === 'cancelled';
  const publicationStatusLabel = !status ? '—' : isCancelled ? 'Cancelled' : isPublished ? 'Published' : 'Pending';
  const publicVisibilityLabel = !status ? '—' : isCancelled ? 'Hidden' : isPublished ? 'Published' : 'Not Published';
  const adminDecisionLabel = isCancelled
    ? 'Cancellation Approved'
    : status ? paymentLabels[status.payment_status] || 'Not Submitted' : '—';
  const publicationPendingReason = isCancelled
    ? 'Admin approved this cancellation. The tender is hidden from Investors and read-only until Admin restarts it.'
    : status?.status === 'awaiting_publication_approval'
    ? 'Payment is approved. This tender is waiting for admin publication review.'
    : status?.status === 'payment_approved'
      ? 'Payment is approved. Publication is pending; contact support if it does not publish shortly.'
      : status?.status === 'payment_verification_pending' || status?.status === 'payment_submitted'
        ? 'Payment proof is under admin verification.'
        : status?.status === 'payment_rejected'
          ? status.status_remarks || 'Payment was rejected. Check Payment & Verification for the admin reason and resubmit.'
          : status?.status === 'resubmission_required'
            ? status.status_remarks || 'Payment proof needs to be corrected and resubmitted.'
          : status?.status === 'awaiting_payment' || status?.payment_status === 'not_submitted'
            ? 'Payment has not been submitted yet.'
            : status?.status_remarks || `Publication is pending because this tender is ${tenderLabels[status?.status] || status?.status || 'not ready'}.`;
  const statusExplanation = ['payment_rejected', 'resubmission_required'].includes(status?.status)
    ? status.status_remarks || publicationPendingReason
    : publicationPendingReason;
  return (
    <div className="organisation-page">
      <PageHeader section="Tender Management" title="Publication Status" description="Track payment verification, Admin decision and public visibility." />
      {error && <div className="organisation-save-note" role="alert">{error}</div>}
      <div className="organisation-status-grid">
        {[
          ['Payment verification', status ? paymentLabels[status.payment_status] || 'Not Submitted' : '—', 'review'],
          ['Admin decision', adminDecisionLabel, 'review'],
          ['Tender publication', publicationStatusLabel, 'review'],
          ['Public visibility', publicVisibilityLabel, 'neutral'],
        ].map(([label, value, tone]) => (
          <Panel title={label} key={label}><span className={`organisation-status status-${tone}`}>{value}</span></Panel>
        ))}
      </div>
      {status && !isPublished && (
        <div className="organisation-save-note" role="status">
          {statusExplanation}
        </div>
      )}
      <Panel title="Tender Details">
        <div className="organisation-detail-grid">
          <div><span>Tender Reference</span><strong>{status?.tender_reference || 'No tender available'}</strong></div>
          <div><span>Current Status</span><strong>{tenderLabels[status?.status] || status?.status || 'No tender available'}</strong></div>
          <div><span>Closing Date</span><strong>{status?.closing_date || 'Not set'}</strong></div>
          <div><span>Published Tender Preview</span><strong>{isCancelled ? 'Unavailable while cancelled' : isPublished ? 'Published and publicly visible' : 'Available after payment approval'}</strong></div>
        </div>
      </Panel>
    </div>
  );
}

export function AmendmentsPage() {
  const [tenders, setTenders] = useState([]);
  const [selectedTender, setSelectedTender] = useState('');
  const [history, setHistory] = useState([]);
  const [historyError, setHistoryError] = useState('');
  const [changes, setChanges] = useState([{ field: '', new_value: '' }]);
  const [result, setResult] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const submitLock = useRef(false);
  const submissionId = useRef(null);
  const eligibleTenders = tenders.filter((tender) => ['published', 'active'].includes(tender.status));
  const currentTender = eligibleTenders.find((tender) => String(tender.id) === selectedTender);

  useEffect(() => {
    let active = true;
    organisationGet('/organisation/tenders/')
      .then((rows) => {
        if (!active) return;
        const eligible = rows.filter((tender) => ['published', 'active'].includes(tender.status));
        setTenders(rows);
        if (eligible[0]) setSelectedTender(String(eligible[0].id));
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load tenders.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!selectedTender) {
      setHistory([]);
      setHistoryError('');
      return;
    }
    let active = true;
    setHistory([]);
    setHistoryError('');
    organisationGet(`/organisation/tenders/${selectedTender}/corrigenda/`)
      .then((rows) => { if (active) setHistory(rows); })
      .catch((requestError) => {
        if (active) {
          const apiMessage = requestError.response?.data?.detail || 'Could not load amendment history.';
          const message = requestError.response?.status === 403
            && apiMessage.includes('Organisation accounts')
            ? 'The API session is not authorized as an Organisation account. Sign out and sign back in with the Organisation account.'
            : apiMessage;
          setHistoryError(message);
          setError(message);
        }
      });
    return () => { active = false; };
  }, [selectedTender]);

  function updateChange(index, key, value) {
    setChanges((current) => current.map((change, changeIndex) => (
      changeIndex === index ? { ...change, [key]: value } : change
    )));
  }

  function updateError(requestError) {
    const data = requestError.response?.data;
    if (requestError.response?.status === 403
      && typeof data?.detail === 'string'
      && data.detail.includes('Organisation accounts')) {
      return 'The API session is not authorized as an Organisation account. Sign out and sign back in with the Organisation account. No amendment request was saved.';
    }
    if (typeof data?.detail === 'string') return data.detail;
    if (typeof data === 'string') return data;
    if (data && typeof data === 'object') {
      const fieldError = Object.values(data).flat().find((value) => typeof value === 'string');
      if (fieldError) return fieldError;
    }
    return 'Could not publish amendment. Please review the form and try again.';
  }

  async function createAmendment(event) {
    event.preventDefault();
    if (!selectedTender || submitLock.current) return;
    submitLock.current = true;
    setBusy(true);
    setError('');
    setResult('');
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const selectedChanges = changes
      .filter((change) => change.field && String(change.new_value).trim())
      .map((change) => ({ field: change.field, new_value: change.new_value }));
    const changedFields = selectedChanges.map((change) => change.field);
    if (new Set(changedFields).size !== changedFields.length) {
      setError('Select each tender field only once.');
      submitLock.current = false;
      setBusy(false);
      return;
    }
    const payload = new FormData();
    [
      'reason',
      'details',
      'amendment_type',
      'deadline_change_explanation',
      'revised_bid_submission_deadline',
      'revised_document_title',
      'replaces_attachment',
    ].forEach((key) => payload.append(key, String(form.get(key) || '')));
    if (!submissionId.current) {
      submissionId.current = globalThis.crypto?.randomUUID
        ? globalThis.crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    }
    payload.append('client_submission_id', submissionId.current);
    payload.append('changes', JSON.stringify(selectedChanges));
    const revisedDocument = form.get('revised_document');
    if (revisedDocument instanceof File && revisedDocument.name) {
      payload.append('revised_document', revisedDocument);
    }
    form.getAll('supporting_documents').forEach((document) => {
      if (document instanceof File && document.name) payload.append('supporting_documents', document);
    });

    try {
      const created = await organisationUpload(
        `/organisation/tenders/${selectedTender}/corrigenda/`,
        payload,
      );
      setResult(`Amendment No. ${created.amendment_number} submitted to Admin for approval.`);
      submissionId.current = null;
      setChanges([{ field: '', new_value: '' }]);
      formElement.reset();
      try {
        const [updatedHistory, updatedTenders] = await Promise.all([
          organisationGet(`/organisation/tenders/${selectedTender}/corrigenda/`),
          organisationGet('/organisation/tenders/'),
        ]);
        setHistory(updatedHistory);
        setTenders(updatedTenders);
      } catch {
        setError('Amendment published, but the history refresh failed. Reload the page to verify it.');
      }
    } catch (requestError) {
      setError(updateError(requestError));
    } finally {
      submitLock.current = false;
      setBusy(false);
    }
  }

  const fieldLabels = {
    description: 'Tender description',
    project_location: 'Project location',
    detailed_work_description: 'Scope of work',
    technical_specifications: 'Technical specifications',
    safety_requirements: 'Safety requirements',
    performance_requirements: 'Performance requirements',
    inspection_requirements: 'Inspection requirements',
    special_conditions: 'Special conditions',
    minimum_experience: 'Minimum experience',
    similar_work_experience: 'Similar work experience',
    required_licences: 'Required licences',
    technical_manpower: 'Technical manpower',
    required_certifications: 'Required certifications',
    financial_eligibility: 'Financial eligibility',
    other_eligibility: 'Other eligibility',
    estimated_value: 'Estimated value',
    tender_fee: 'Tender fee',
    emd_amount: 'EMD amount',
    emd_exemption_conditions: 'EMD exemption conditions',
    contract_duration: 'Contract duration',
    payment_terms: 'Payment terms',
    applicable_taxes: 'Applicable taxes',
    commercial_conditions: 'Commercial conditions',
    general_terms: 'General terms',
    contract_conditions: 'Contract conditions',
    warranty: 'Warranty',
    penalties: 'Penalties',
    delay_conditions: 'Delay conditions',
    safety_responsibilities: 'Safety responsibilities',
  };

  function formatValue(value) {
    if (value === null || value === undefined || value === '') return 'Not set';
    return String(value).replace('T', ' ').slice(0, 40);
  }

  return (
    <div className="organisation-page organisation-page--amendments">
      <PageHeader section="Tender Management" title="Corrigendum / Amendments" description="Submit official tender updates for Admin approval and preserve their history." />
      {error && <div className="organisation-save-note organisation-save-note--error" role="alert">{error}</div>}
      {result && <div className="organisation-save-note" role="status">{result}</div>}
      <Panel title="Amendment History">
        <div className="organisation-amendment-filter">
          <label className="organisation-field">
            <span>Organisation-owned published tender</span>
            <select
              value={selectedTender}
              onChange={(event) => setSelectedTender(event.target.value)}
              disabled={loading || !eligibleTenders.length}
            >
              {eligibleTenders.map((tender) => (
                <option value={tender.id} key={tender.id}>{tender.tender_reference} — {tender.tender_title}</option>
              ))}
            </select>
          </label>
          {currentTender && (
            <span>
              Current deadline: {currentTender.bid_submission_deadline?.replace('T', ' ').slice(0, 16) || 'Not set'}
              {' · '}{currentTender.bid_count || 0} submitted bid(s)
            </span>
          )}
        </div>
        {loading ? <div className="organisation-empty-state" role="status">Loading eligible tenders…</div> : null}
        {!loading && !eligibleTenders.length ? (
          <div className="organisation-empty-state"><FiFileIcon /><strong>No eligible tender.</strong><p>Only published or active tenders can be amended.</p></div>
        ) : null}
        {!loading && eligibleTenders.length > 0 && !history.length && !historyError ? (
          <div className="organisation-empty-state"><FiFileIcon /><strong>No amendment request has been submitted.</strong><p>Submitted requests and published amendment history for this tender will appear here.</p></div>
        ) : null}
        <div className="organisation-amendment-timeline">
          {history.map((item) => (
            <article className="organisation-amendment-card" key={item.id} id={`organisation-amendment-${item.id}`}>
              <header>
                <div><strong>Amendment No. {item.amendment_number}</strong><span>{item.issue_date} · {item.amendment_type?.replaceAll('_', ' ')}</span></div>
                <span className={`organisation-status status-${item.status}`}>
                  {item.status === 'requested' ? 'Pending Admin approval' : item.status}
                </span>
              </header>
              <dl className="organisation-amendment-meta">
                <div><dt>Reason</dt><dd>{item.reason}</dd></div>
                <div><dt>Details</dt><dd>{item.details}</dd></div>
              </dl>
              {Object.keys(item.new_values || {}).length > 0 && (
                <div className="organisation-table-wrap">
                  <table className="organisation-table">
                    <thead><tr><th>Changed field</th><th>Original value</th><th>{item.status === 'published' ? 'Revised value' : 'Proposed value'}</th></tr></thead>
                    <tbody>{Object.entries(item.new_values).map(([field, value]) => (
                      <tr key={field}>
                        <td>{fieldLabels[field] || field.replaceAll('_', ' ')}</td>
                        <td>{formatValue(item.previous_values?.[field])}</td>
                        <td>{formatValue(value)}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
              {item.revised_bid_submission_deadline && <p className="organisation-amendment-deadline">{item.status === 'published' ? 'Current revised deadline' : 'Requested deadline'}: {item.revised_bid_submission_deadline.replace('T', ' ').slice(0, 16)}</p>}
              {item.replaces_attachment && <p className="organisation-amendment-document">Replaces <a href={apiFileUrl(item.replaces_attachment.download_url)} target="_blank" rel="noreferrer">{item.replaces_attachment.title}</a></p>}
              {item.revised_document_url && <p className="organisation-amendment-document">Revised document: <a href={apiFileUrl(`${item.revised_document_url}?download=1`)} target="_blank" rel="noreferrer">{item.revised_document_title || 'Download document'}</a></p>}
              {item.supporting_documents?.map((document) => <p className="organisation-amendment-document" key={document.id}>Supporting document: <a href={apiFileUrl(`${document.download_url}?download=1`)} target="_blank" rel="noreferrer">{document.title}</a></p>)}
              {item.review_remarks && <p className="organisation-amendment-review">Admin decision: {item.review_remarks}</p>}
              <footer>
                {item.status === 'published'
                  ? `Published ${item.published_at?.replace('T', ' ').slice(0, 16)} · ${item.notification_count} Investor notification(s)`
                  : item.status === 'rejected'
                    ? `Reviewed by ${item.reviewed_by_name || 'Admin'} · ${item.reviewed_at?.replace('T', ' ').slice(0, 16)}`
                    : `Submitted for Admin approval · ${item.created_at?.replace('T', ' ').slice(0, 16)}`}
              </footer>
            </article>
          ))}
        </div>
      </Panel>
      {eligibleTenders.length > 0 && (
        <form className="organisation-panel" onSubmit={createAmendment}>
          <div className="organisation-panel-heading"><h2>Create Amendment</h2></div>
          {currentTender?.bid_count > 0 && (
            <div className="organisation-amendment-warning" role="note">
              This tender has submitted bids. Existing bids stay unchanged; technical, eligibility, commercial and document replacements are locked. Deadline extensions and explanatory notices remain available until bid opening.
            </div>
          )}
          <div className="organisation-form-grid organisation-form-grid--panel">
            <label className="organisation-field">
              <span>Tender <b aria-hidden="true">*</b></span>
              <select value={selectedTender} onChange={(event) => setSelectedTender(event.target.value)} required>
                {eligibleTenders.map((tender) => <option value={tender.id} key={tender.id}>{tender.tender_reference} — {tender.tender_title}</option>)}
              </select>
            </label>
            <label className="organisation-field"><span>Amendment number</span><input value={currentTender ? `Next: ${Math.max(0, ...history.map((item) => item.amendment_number)) + 1}` : 'Generated on submission'} disabled /></label>
            <label className="organisation-field"><span>Amendment type <b aria-hidden="true">*</b></span>
              <select name="amendment_type" required defaultValue="correction">
                <option value="correction">Correction in tender details</option>
                <option value="deadline">Deadline extension</option>
                <option value="technical">Technical specification change</option>
                <option value="eligibility">Eligibility criteria change</option>
                <option value="commercial">Financial / commercial condition change</option>
                <option value="document">Document replacement / addition</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label className="organisation-field"><span>Reason for amendment <b aria-hidden="true">*</b></span><input name="reason" maxLength="2000" required /></label>
            <label className="organisation-field organisation-field--wide"><span>Amendment details <b aria-hidden="true">*</b></span><textarea name="details" rows="4" required /></label>
            <div className="organisation-field organisation-field--wide">
              <span>Actual tender field changes (optional)</span>
              {changes.map((change, index) => (
                <div className="organisation-amendment-change-row" key={`change-${index}`}>
                  <select aria-label={`Tender field ${index + 1}`} value={change.field} onChange={(event) => updateChange(index, 'field', event.target.value)}>
                    <option value="">Select a field</option>
                    {Object.entries(fieldLabels).map(([field, label]) => <option value={field} key={field}>{label}</option>)}
                  </select>
                  {['estimated_value', 'tender_fee', 'emd_amount'].includes(change.field)
                    ? <input aria-label={`Revised ${fieldLabels[change.field] || 'value'}`} type="number" min="0" step="0.01" value={change.new_value} onChange={(event) => updateChange(index, 'new_value', event.target.value)} placeholder="Revised value" />
                    : <textarea aria-label={`Revised ${fieldLabels[change.field] || 'value'}`} rows="2" value={change.new_value} onChange={(event) => updateChange(index, 'new_value', event.target.value)} placeholder="Enter the complete revised value" />}
                  {changes.length > 1 && <button type="button" className="organisation-secondary-action" onClick={() => setChanges((current) => current.filter((_change, rowIndex) => rowIndex !== index))}>Remove</button>}
                </div>
              ))}
              <button type="button" className="organisation-secondary-action organisation-amendment-add" onClick={() => setChanges((current) => [...current, { field: '', new_value: '' }])}>Add another field change</button>
            </div>
            <label className="organisation-field"><span>Revised bid submission deadline (optional)</span><input name="revised_bid_submission_deadline" type="datetime-local" /></label>
            <label className="organisation-field"><span>Deadline shortening explanation</span><input name="deadline_change_explanation" maxLength="2000" /></label>
            <label className="organisation-field"><span>Revised document title (optional)</span><input name="revised_document_title" maxLength="200" /></label>
            <label className="organisation-field"><span>Document being replaced (optional)</span>
              <select name="replaces_attachment" defaultValue="">
                <option value="">No replacement / additional document</option>
                {(currentTender?.attachments || []).map((attachment) => <option value={attachment.id} key={attachment.id}>{attachment.title}</option>)}
              </select>
            </label>
            <label className="organisation-upload-row"><span>Revised tender document (optional)</span><input name="revised_document" type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx" /><b><FiUpload /> Choose revised document (10 MB max)</b></label>
            <label className="organisation-upload-row"><span>Supporting documents (optional, up to 5)</span><input name="supporting_documents" type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx" multiple /><b><FiUpload /> Choose supporting files</b></label>
          </div>
          <button type="submit" className="organisation-primary-action organisation-inline-button" disabled={busy || !selectedTender}>
            {busy ? 'Submitting request…' : 'Submit for Admin approval'}
          </button>
        </form>
      )}
    </div>
  );
}

function FiFileIcon() {
  return <FiFileText />;
}

export function TenderCancellationPage() {
  const [tenders, setTenders] = useState([]);
  const [selectedTender, setSelectedTender] = useState('');
  const [history, setHistory] = useState([]);
  const [result, setResult] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    organisationGet('/organisation/tenders/')
      .then((rows) => { setTenders(rows); if (rows[0]) setSelectedTender(String(rows[0].id)); })
      .catch(() => setResult('Could not load tenders.'));
  }, []);
  useEffect(() => {
    if (!selectedTender) return;
    setHistory([]);
    organisationGet(`/organisation/tenders/${selectedTender}/cancellations/history/`)
      .then(setHistory)
      .catch((error) => {
        setHistory([]);
        if (error.response?.status !== 404) setResult(error.response?.data?.detail || 'Could not load cancellation history.');
      });
  }, [selectedTender]);
  async function submitCancellation(event) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(true);
    setResult('');
    try {
      await organisationUpload(`/organisation/tenders/${selectedTender}/cancellations/`, form);
      setResult('Cancellation request sent to Admin for review.');
      formElement.reset();
    } catch (error) {
      setResult(error.response?.data?.detail || 'Could not submit cancellation.');
      setBusy(false);
      return;
    }
    try {
      const rows = await organisationGet(`/organisation/tenders/${selectedTender}/cancellations/history/`);
      setHistory(rows);
    } catch (error) {
      setResult(error.response?.data?.detail || 'Request submitted, but could not reload cancellation history.');
    } finally {
      setBusy(false);
    }
  }
  const hasPendingRequest = history.some((item) => item.status === 'requested');
  const selectedTenderRecord = tenders.find((tender) => String(tender.id) === selectedTender);
  const selectedTenderIsCancelled = selectedTenderRecord?.status === 'cancelled';
  return (
    <div className="organisation-page">
      <PageHeader section="Tender Management" title="Tender Cancellation" description="Submit a cancellation request with reason and supporting documents." />
      {result && <div className="organisation-save-note">{result}</div>}
      <form className="organisation-panel" onSubmit={submitCancellation}>
        <div className="organisation-panel-heading"><h2>Cancellation Request</h2></div>
        <div className="organisation-form-grid organisation-form-grid--panel">
          <label className="organisation-field"><span>Select tender</span><select value={selectedTender} onChange={(event) => setSelectedTender(event.target.value)}>{tenders.map((tender) => <option value={tender.id} key={tender.id}>{tender.tender_reference}</option>)}</select></label>
          {selectedTenderIsCancelled ? (
            <p className="organisation-save-note organisation-field--wide" role="status">This tender was cancelled by Admin and is read-only. Its cancellation history is available below.</p>
          ) : (
            <>
              <label className="organisation-field organisation-field--wide"><span>Reason for cancellation</span><textarea name="reason" required rows="5" /></label>
              <label className="organisation-upload-row organisation-field--wide"><span>Supporting document (optional)</span><input name="supporting_document" type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx" /><b><FiUpload /> Choose file</b></label>
            </>
          )}
        </div>
        {!selectedTenderIsCancelled && hasPendingRequest && <p className="organisation-form-hint">A cancellation request is already with Admin for review.</p>}
        {!selectedTenderIsCancelled && <button type="submit" className="organisation-primary-action organisation-inline-button" disabled={busy || !selectedTender || hasPendingRequest}>{busy ? 'Submitting…' : 'Submit Cancellation Request'}</button>}
      </form>
      <Panel title="Cancellation History">
        {history.length ? history.map((item) => (
          <article className="organisation-query-card" key={item.id}>
            <div><strong>Request · {item.status.replaceAll('_', ' ')}</strong><span>{item.created_at?.replace('T', ' ').slice(0, 16)}</span></div>
            <p><strong>Reason:</strong> {item.reason}</p>
            {item.remarks && <p><strong>Admin decision:</strong> {item.remarks}</p>}
            {item.history?.map((entry) => <small key={entry.id}>{entry.status.replaceAll('_', ' ')} · {entry.remarks} · {entry.created_at?.replace('T', ' ').slice(0, 16)}</small>)}
          </article>
        )) : <p>No cancellation history.</p>}
      </Panel>
    </div>
  );
}

const FINANCIAL_BID_STATUS_LABELS = {
  not_submitted: 'Not Submitted',
  submitted: 'Submitted (Sealed)',
  opened: 'Opened',
  pending: 'Pending Review',
  under_review: 'Under Review',
  responsive: 'Responsive',
  non_responsive: 'Non-Responsive',
  further_review: 'Further Review',
};

export function ReceivedBidsPage() {
  const [bids, setBids] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    organisationGet('/organisation/bids/')
      .then(setBids)
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load bids.'));
  }, []);
  return (
    <div className="organisation-page">
      <PageHeader section="Bid Management" title="Received Bids" description="Bid submissions for published tenders." />
      {error && <div className="organisation-save-note" role="alert">{error}</div>}
      <Panel title="Bid List">
        <div className="organisation-table-wrap">
          <table className="organisation-table organisation-table--wide"><thead><tr><th>Bid Reference</th><th>Bidder</th><th>Submitted</th><th>Technical</th><th>Financial</th><th>Application details</th></tr></thead>
            <tbody>{bids.map((bid) => (
              <tr key={bid.id}>
                <td>{bid.bid_reference}</td>
                <td><BidderIdentity bid={bid} /></td>
                <td>{bid.submission_time?.replace('T', ' ').slice(0, 16)}</td>
                <td><span className="organisation-status status-approved">{bid.status}</span></td>
                <td>
                  <span className={`organisation-status ${bid.financial_bid_status && bid.financial_bid_status !== 'not_submitted' ? 'status-review' : ''}`}>
                    {FINANCIAL_BID_STATUS_LABELS[bid.financial_bid_status] || 'Not Submitted'}
                  </span>
                </td>
                <td>
                  <details className="organisation-bid-details">
                    <summary>View submission</summary>
                    <div>
                      <strong>Eligibility confirmations</strong>
                      {Object.entries(bid.application_data?.declarations || {}).length
                        ? Object.entries(bid.application_data.declarations).map(([field, confirmed]) => (
                          <p key={field}>{field.replaceAll('_', ' ')}: {confirmed ? 'Confirmed' : 'Not confirmed'}</p>
                        ))
                        : <p>No additional confirmations were recorded.</p>}
                      <p>Terms accepted: {bid.application_data?.terms_accepted ? 'Yes' : 'No'}</p>
                      <strong>Submitted documents</strong>
                      {bid.documents?.length ? bid.documents.map((document) => (
                        <p key={document.id}>
                          {document.category}: <a href={apiFileUrl(document.preview_url)} target="_blank" rel="noreferrer">View</a>
                          {' · '}<a href={apiFileUrl(document.download_url)}>Download</a>
                        </p>
                      )) : <p>No technical documents uploaded.</p>}
                    </div>
                  </details>
                </td>
              </tr>
            ))}</tbody>
            {!bids.length && <tbody><tr><td colSpan="6">No bids received.</td></tr></tbody>}
          </table>
        </div>
      </Panel>
    </div>
  );
}

export function ClarificationsPage() {
  const [bids, setBids] = useState([]);
  const [selectedBid, setSelectedBid] = useState('');
  const [queries, setQueries] = useState([]);
  const [message, setMessage] = useState('');
  useEffect(() => {
    organisationGet('/organisation/bids/').then((rows) => { setBids(rows); if (rows[0]) setSelectedBid(String(rows[0].id)); }).catch(() => setBids([]));
  }, []);
  useEffect(() => {
    if (!selectedBid) return;
    organisationGet(`/organisation/bids/${selectedBid}/clarifications/`).then(setQueries).catch(() => setQueries([]));
  }, [selectedBid]);
  async function respond(event, query) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await organisationWrite('post', `/organisation/bids/${selectedBid}/clarifications/`, {
      clarification_id: query.id,
      response: form.get('response'),
    }).then(() => setMessage('Response saved.')).catch((error) => setMessage(error.response?.data?.detail || 'Could not save response.'));
    organisationGet(`/organisation/bids/${selectedBid}/clarifications/`).then(setQueries).catch(() => setQueries([]));
  }
  return (
    <div className="organisation-page">
      <PageHeader section="Bid Management" title="Bidder Clarifications" description="Respond to bidder queries and maintain communication history." />
      {message && <div className="organisation-save-note">{message}</div>}
      <Panel title="Open Clarification">
        {bids.length ? <label className="organisation-field organisation-form-grid--panel"><span>Select bid</span><select value={selectedBid} onChange={(event) => setSelectedBid(event.target.value)}>{bids.map((bid) => <option value={bid.id} key={bid.id}>{bid.bid_reference}</option>)}</select></label> : <p className="organisation-form-grid--panel">No bid clarifications available.</p>}
        {queries.map((query) => (
          <article className="organisation-query-card" key={query.id}>
            <div><strong>Bid clarification</strong><span>{query.created_at?.replace('T', ' ').slice(0, 16)}</span></div>
            <p>{query.query}</p>
            <p>Status: {String(query.status || 'open').replaceAll('_', ' ')}</p>
            {query.response && <p><strong>Response:</strong> {query.response}</p>}
            {query.submitted_by_role === 'investor' && query.status === 'open' && (
              <form onSubmit={(event) => respond(event, query)}>
                <textarea name="response" rows="4" required maxLength={4000} placeholder="Enter clarification response" />
                <button type="submit" className="organisation-primary-action">Send Response</button>
              </form>
            )}
          </article>
        ))}
      </Panel>
    </div>
  );
}

export function TenderAwardPage() {
  const [tenders, setTenders] = useState([]);
  const [bids, setBids] = useState([]);
  const [financialEvaluation, setFinancialEvaluation] = useState(null);
  const [savedAward, setSavedAward] = useState(null);
  const [selectedTender, setSelectedTender] = useState('');
  const [selectedBid, setSelectedBid] = useState('');
  const [awardAmount, setAwardAmount] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    organisationGet('/organisation/tenders/')
      .then((rows) => {
        setTenders(rows);
        const preferred = rows.find((tender) => tender.status === 'closed') || rows[0];
        if (preferred) setSelectedTender(String(preferred.id));
      })
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load tenders.'))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => {
    if (!selectedTender) return;
    let active = true;
    setLoading(true);
    setError('');
    setMessage('');
    setSelectedBid('');
    setAwardAmount('');
    setSavedAward(null);
    setFinancialEvaluation(null);
    Promise.all([
      organisationGet(`/organisation/bids/?tender=${selectedTender}`),
      organisationGet(`/organisation/tenders/${selectedTender}/financial-evaluation/`),
      organisationGet(`/organisation/tenders/${selectedTender}/award/`),
    ])
      .then(([bidRows, evaluation, award]) => {
        if (!active) return;
        setBids(bidRows);
        setFinancialEvaluation(evaluation);
        setSavedAward(award);
        if (award) setSelectedBid(String(award.selected_bid));
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load bidders and evaluation status.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [selectedTender]);
  const financialRows = new Map(
    (financialEvaluation?.comparative_statement || []).map((row) => [String(row.bid_id), row]),
  );
  const evaluationFinalised = Boolean(financialEvaluation?.tender?.evaluation_finalised);
  const eligible = (bid) => Boolean(bid
    && ['submitted', 'technical_pending', 'qualified', 'awarded'].includes(bid.status)
    && evaluationFinalised
    && financialRows.get(String(bid.id))?.evaluation_status === 'responsive');
  const selectedBidRow = bids.find((bid) => String(bid.id) === selectedBid);
  const bidderEligibilityLabel = (bid) => (
    eligible(bid)
      ? 'Eligible for award'
      : !['submitted', 'technical_pending', 'qualified', 'awarded'].includes(bid.status)
        ? `Application ${bid.status.replaceAll('_', ' ')}`
        : evaluationFinalised
          ? 'Not financially responsive'
          : 'Financial evaluation pending'
  );
  function chooseBid(bid) {
    setSelectedBid(String(bid.id));
    setAwardAmount(financialRows.get(String(bid.id))?.quoted_amount || '');
  }

  async function createAward(event) {
    event.preventDefault();
    if (!selectedBidRow || !eligible(selectedBidRow)) {
      setError('Choose a financially responsive bidder after financial evaluation is finalised.');
      return;
    }
    setSaving(true);
    setError('');
    setMessage('');
    try {
      const formData = new FormData(event.currentTarget);
      formData.set('selected_bid', selectedBid);
      const award = await organisationUpload(`/organisation/tenders/${selectedTender}/award/`, formData);
      setSavedAward(award);
      setMessage('Award saved and published to the selected Investor’s Awards page.');
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not save the award.');
    } finally {
      setSaving(false);
    }
  }
  const currentTender = tenders.find((tender) => String(tender.id) === selectedTender);
  const awardedBid = bids.find((bid) => String(bid.id) === String(savedAward?.selected_bid));
  return (
    <div className="organisation-page">
      <PageHeader section="Bid Management" title="Tender Award" description="Review eligible bids, record the award and publish its details to the selected Investor." />
      {error && <div className="organisation-save-note organisation-save-note--error" role="alert">{error}</div>}
      {message && <div className="organisation-save-note" role="status">{message}</div>}
      <Panel title="Tender and bidder">
        <div className="organisation-form-grid organisation-form-grid--panel">
          <label className="organisation-field">
            <span>Tender</span>
            <select value={selectedTender} onChange={(event) => setSelectedTender(event.target.value)} disabled={loading || Boolean(savedAward)}>
              {!tenders.length && <option value="">No tenders available</option>}
              {tenders.map((tender) => <option value={tender.id} key={tender.id}>{tender.tender_reference} · {tender.tender_title}</option>)}
            </select>
          </label>
          <label className="organisation-field organisation-field--wide">
            <span>Selected bidder</span>
            <select
              value={selectedBid}
              onChange={(event) => {
                const nextBid = event.target.value;
                const nextBidRow = bids.find((bid) => String(bid.id) === nextBid);
                if (nextBidRow) chooseBid(nextBidRow);
                else {
                  setSelectedBid('');
                  setAwardAmount('');
                }
              }}
              disabled={loading || Boolean(savedAward) || !bids.length}
              required
            >
              <option value="">Select a financially responsive bidder</option>
              {bids.map((bid) => (
                <option key={bid.id} value={bid.id} disabled={!eligible(bid)}>
                  {(bid.bidder_company_name || bid.bidder_name)} · {bid.bid_reference} · {bidderEligibilityLabel(bid)}
                </option>
              ))}
            </select>
            {selectedBidRow && <BidderIdentity bid={selectedBidRow} />}
            {!loading && !bids.length && <small>No applications have been submitted for this tender.</small>}
          </label>
        </div>
        {bids.length > 0 && (
          <div className="organisation-award-bidder-list" aria-label="Submitted bidders for this tender">
            <h3>Submitted bidders <span>{bids.length}</span></h3>
            {bids.map((bid) => (
            <article className={`organisation-award-bidder${selectedBid === String(bid.id) ? ' is-selected' : ''}`} key={bid.id}>
              <div>
                <strong>{bid.bidder_company_name || bid.bidder_name}</strong>
                <span>{bid.bid_reference}{bid.bidder_company_name && bid.bidder_name ? ` · ${bid.bidder_name}` : ''}</span>
              </div>
              <span className={`organisation-award-eligibility${eligible(bid) ? ' is-eligible' : ''}`}>
                {bidderEligibilityLabel(bid)}
              </span>
              <button type="button" className="organisation-secondary-action" onClick={() => chooseBid(bid)} disabled={!eligible(bid) || Boolean(savedAward)}>
                {selectedBid === String(bid.id) ? 'Selected' : 'Select bidder'}
              </button>
            </article>
            ))}
          </div>
        )}
        {savedAward && (
          <div className="organisation-award-saved" role="status">
            <FiCheckCircle aria-hidden="true" />
            <div>
              <strong>{savedAward.status === 'award_approved' ? 'Award published to the selected Investor' : 'An award proposal already exists for this tender'}</strong>
              <span>{awardedBid?.bidder_company_name || awardedBid?.bidder_name || `Bid #${savedAward.selected_bid}`} · {savedAward.award_amount} · {savedAward.award_date}</span>
            </div>
          </div>
        )}
      </Panel>
      {!savedAward && (
        <form onSubmit={createAward}>
          <div className="organisation-dashboard-grid">
            <Panel title="Award details">
              <div className="organisation-form-grid organisation-form-grid--panel">
                <label className="organisation-field">
                  <span>Award amount</span>
                  <input name="award_amount" type="number" min="0.01" step="0.01" value={awardAmount} onChange={(event) => setAwardAmount(event.target.value)} required disabled={!eligible(selectedBidRow)} />
                  <small>Defaults to the selected bidder’s submitted BOQ total; adjust only if the approved award differs.</small>
                </label>
                <label className="organisation-field">
                  <span>Award date</span>
                  <input name="award_date" type="date" required disabled={!eligible(selectedBidRow)} />
                </label>
                <label className="organisation-field organisation-field--wide">
                  <span>Award remarks</span>
                  <textarea name="remarks" rows="4" maxLength="4000" disabled={!eligible(selectedBidRow)} placeholder="Add the award decision or relevant conditions." />
                </label>
              </div>
            </Panel>
            <Panel title="Award documents">
              <label className="organisation-upload-row">
                <span>Letter of Award (PDF, Word or Excel · max 10 MB)</span>
                <input name="letter_of_award" type="file" accept=".pdf,.doc,.docx,.xls,.xlsx" disabled={!eligible(selectedBidRow)} />
                <b><FiUpload aria-hidden="true" /> Choose Letter of Award</b>
              </label>
              <label className="organisation-upload-row">
                <span>Work order (PDF, Word or Excel · max 10 MB)</span>
                <input name="work_order" type="file" accept=".pdf,.doc,.docx,.xls,.xlsx" disabled={!eligible(selectedBidRow)} />
                <b><FiUpload aria-hidden="true" /> Choose work order</b>
              </label>
            </Panel>
          </div>
          <button type="submit" className="organisation-primary-action organisation-inline-button" disabled={saving || loading || !eligible(selectedBidRow)}>
            {saving ? 'Saving award…' : 'Save and publish award'}
          </button>
          {!evaluationFinalised && currentTender && (
            <p className="organisation-info-note">Financial evaluation for {currentTender.tender_reference} must be finalised before an award can be published. All applicants remain visible; only financially responsive bidders can be selected.</p>
          )}
        </form>
      )}
    </div>
  );
}

export function ContractTrackingPage() {
  const [tenders, setTenders] = useState([]);
  const [selectedTender, setSelectedTender] = useState('');
  const [award, setAward] = useState(null);
  const [contract, setContract] = useState(null);
  const [milestones, setMilestones] = useState([]);
  const [progress, setProgress] = useState([]);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  async function loadContractData(tenderId) {
    if (!tenderId) return;
    const [awardData, contractData, milestoneData, progressData] = await Promise.all([
      organisationGet(`/organisation/tenders/${tenderId}/award/`).catch(() => null),
      organisationGet(`/organisation/tenders/${tenderId}/contract/`).catch(() => null),
      organisationGet(`/organisation/tenders/${tenderId}/contract/milestones/`).catch(() => []),
      organisationGet(`/organisation/tenders/${tenderId}/contract/progress/`).catch(() => []),
    ]);
    setAward(awardData);
    setContract(contractData);
    setMilestones(Array.isArray(milestoneData) ? milestoneData : []);
    setProgress(Array.isArray(progressData) ? progressData : []);
  }

  useEffect(() => {
    organisationGet('/organisation/tenders/').then((rows) => {
      setTenders(rows);
      if (rows[0]) setSelectedTender(String(rows[0].id));
    }).catch(() => setTenders([]));
  }, []);

  useEffect(() => {
    loadContractData(selectedTender);
  }, [selectedTender]);

  return (
    <div className="organisation-page">
      <PageHeader section="Bid Management" title="Contract & Work Tracking" description="Track agreement, milestones and completion records." />
      {tenders.length > 0 && <div className="organisation-form-grid--panel"><label className="organisation-field"><span>Select tender</span><select value={selectedTender} onChange={(event) => { setMessage(''); setSelectedTender(event.target.value); }}>{tenders.map((tender) => <option value={tender.id} key={tender.id}>{tender.tender_reference}</option>)}</select></label></div>}
      {message && <div className="organisation-save-note" role="status">{message}</div>}
      <div className="organisation-status-grid">
        {[['Contract start', contract?.start_date || 'Not set'], ['Contract number', contract?.contract_number || 'Not set'], ['Completion status', contract?.completion_status || 'Not set'], ['Work progress records', String(progress.length)]].map(([label, value]) => <Panel title={label} key={label}><strong className="organisation-big-value">{value}</strong></Panel>)}
      </div>

      {!contract && (
        <Panel title="Create Contract">
          {award ? (
            <form className="organisation-form-grid organisation-form-grid--panel" onSubmit={async (event) => {
              event.preventDefault();
              const formElement = event.currentTarget;
              const formData = new FormData(formElement);
              setBusy(true);
              setMessage('');
              try {
                await organisationUpload(`/organisation/tenders/${selectedTender}/contract/`, formData);
                setMessage('Contract created.');
                formElement.reset();
                await loadContractData(selectedTender);
              } catch (error) {
                setMessage(error.response?.data?.detail || 'Could not create contract.');
              } finally {
                setBusy(false);
              }
            }}>
              <label className="organisation-field"><span>Contract number</span><input name="contract_number" required maxLength={100} placeholder="e.g. CON/2026/001" /></label>
              <label className="organisation-field"><span>Contract amount (INR)</span><input name="contract_amount" type="number" step="0.01" min="0.01" required defaultValue={award.award_amount || ''} /></label>
              <label className="organisation-field"><span>Start date</span><input name="start_date" type="date" required /></label>
              <label className="organisation-field"><span>End date</span><input name="end_date" type="date" required /></label>
              <label className="organisation-upload-row"><span>Agreement document (optional)</span><input name="agreement_document" type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx" /><b><FiUpload /> Choose file</b></label>
              <label className="organisation-upload-row"><span>Work order (optional)</span><input name="work_order" type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx" /><b><FiUpload /> Choose file</b></label>
              <button type="submit" className="organisation-primary-action organisation-inline-button" disabled={busy}>Create Contract</button>
            </form>
          ) : (
            <p>Approve a Tender Award before creating a contract for this tender.</p>
          )}
        </Panel>
      )}

      <Panel title="Milestones">
        <div className="organisation-table-wrap"><table className="organisation-table organisation-table--wide"><thead><tr><th>Milestone</th><th>Target Date</th><th>Status</th><th>Progress</th></tr></thead><tbody>{milestones.map((item) => <tr key={item.id}><td>{item.title}</td><td>{item.target_date || 'Not set'}</td><td>{item.status}</td><td>{item.progress_percent}%</td></tr>)}</tbody>{!milestones.length && <tbody><tr><td colSpan="4">No milestones recorded.</td></tr></tbody>}</table></div>
        {contract && (
          <form className="organisation-form-grid organisation-form-grid--panel" onSubmit={async (event) => {
            event.preventDefault();
            const formElement = event.currentTarget;
            const form = new FormData(formElement);
            setBusy(true);
            setMessage('');
            try {
              await organisationWrite('post', `/organisation/tenders/${selectedTender}/contract/milestones/`, {
                title: form.get('title'), target_date: form.get('target_date') || null,
                status: form.get('status'), progress_percent: form.get('progress_percent') || 0,
              });
              setMessage('Milestone saved.');
              formElement.reset();
              await loadContractData(selectedTender);
            } catch (error) {
              setMessage(error.response?.data?.detail || 'Could not save milestone.');
            } finally {
              setBusy(false);
            }
          }}>
            <label className="organisation-field"><span>Milestone title</span><input name="title" required /></label>
            <label className="organisation-field"><span>Target date</span><input name="target_date" type="date" /></label>
            <label className="organisation-field"><span>Status</span><select name="status"><option>pending</option><option>in_progress</option><option>completed</option></select></label>
            <label className="organisation-field"><span>Progress %</span><input name="progress_percent" type="number" min="0" max="100" /></label>
            <button type="submit" className="organisation-primary-action organisation-inline-button" disabled={busy}>Add Milestone</button>
          </form>
        )}
      </Panel>

      <Panel title="Work Progress Records">
        <div className="organisation-table-wrap"><table className="organisation-table organisation-table--wide"><thead><tr><th>Inspection Date</th><th>Progress</th><th>Description</th><th>Recorded</th></tr></thead><tbody>{progress.map((item) => <tr key={item.id}><td>{item.inspection_date || 'Not set'}</td><td>{item.progress_percent}%</td><td>{item.description}</td><td>{item.created_at?.slice(0, 10)}</td></tr>)}</tbody>{!progress.length && <tbody><tr><td colSpan="4">No progress records saved.</td></tr></tbody>}</table></div>
        {contract && (
          <form className="organisation-form-grid organisation-form-grid--panel" onSubmit={async (event) => {
            event.preventDefault();
            const formElement = event.currentTarget;
            const formData = new FormData(formElement);
            setBusy(true);
            setMessage('');
            try {
              await organisationUpload(`/organisation/tenders/${selectedTender}/contract/progress/`, formData);
              setMessage('Work progress recorded.');
              formElement.reset();
              await loadContractData(selectedTender);
            } catch (error) {
              setMessage(error.response?.data?.detail || 'Could not save work progress.');
            } finally {
              setBusy(false);
            }
          }}>
            <label className="organisation-field"><span>Progress %</span><input name="progress_percent" type="number" min="0" max="100" required /></label>
            <label className="organisation-field"><span>Inspection date</span><input name="inspection_date" type="date" /></label>
            <label className="organisation-field organisation-field--wide"><span>Inspection description</span><textarea name="description" rows="2" required /></label>
            <label className="organisation-upload-row organisation-field--wide"><span>Inspection document (optional)</span><input name="attachment" type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx" /><b><FiUpload /> Choose file</b></label>
            <button type="submit" className="organisation-primary-action organisation-inline-button" disabled={busy}>Record Progress</button>
          </form>
        )}
      </Panel>
    </div>
  );
}

export function ReportsDocumentsPage() {
  const [reports, setReports] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    organisationGet('/organisation/reports/')
      .then(setReports)
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load reports.'));
  }, []);
  return (
    <div className="organisation-page">
      <PageHeader section="Records & Support" title="Reports & Documents" description="Download interfaces for tender, bid, award and contract records." />
      {error && <div className="organisation-save-note" role="alert">{error}</div>}
      <div className="organisation-report-grid">
        {[
          ['Tender summary report', reports?.tenders?.length || 0],
          ['Bid report', reports?.bids?.length || 0],
          ['Comparative statements', reports?.comparative_statements?.length || 0],
          ['Award report', reports?.awards?.length || 0],
          ['Payment records', reports?.payments?.length || 0],
          ['Contract records', reports?.contracts?.length || 0],
        ].map(([report, count]) => (
          <article className="organisation-report-card" key={report}><FiDownload /><div><strong>{report}</strong><span>{count} record(s)</span></div></article>
        ))}
        {!reports && <p>No report data loaded.</p>}
      </div>
    </div>
  );
}

export function NotificationsPage() {
  const [notifications, setNotifications] = useState([]);
  const [error, setError] = useState('');
  const [markingId, setMarkingId] = useState(null);
  useEffect(() => {
    organisationGet('/organisation/notifications/')
      .then(setNotifications)
      .catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load notifications.'));
  }, []);

  async function markAsRead(notificationId) {
    if (markingId) return;
    setMarkingId(notificationId);
    setError('');
    try {
      const updated = await organisationWrite(
        'post',
        `/organisation/notifications/${notificationId}/read/`,
        {},
      );
      setNotifications((current) => current.map((item) => item.id === updated.id ? updated : item));
      window.dispatchEvent(new Event('organisation-notifications-updated'));
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not mark the notification as read.');
    } finally {
      setMarkingId(null);
    }
  }

  return (
    <div className="organisation-page">
      <PageHeader section="Records & Support" title="Notifications" description="Review Organisation system and tender notifications." />
      {error && <div className="organisation-save-note" role="alert">{error}</div>}
      <Panel title="Recent Notifications">
        <div className="organisation-notification-list">
          {notifications.map((item) => (
            <article key={item.id}>
              <span className={item.is_read ? '' : 'unread'}><FiFileText /></span>
              <div><strong>{item.title}</strong><p>{item.message}</p><small>{item.created_at?.replace('T', ' ').slice(0, 16)}</small></div>
              {!item.is_read && <button type="button" disabled={markingId !== null} onClick={() => markAsRead(item.id)}>{markingId === item.id ? 'Saving…' : 'Mark as read'}</button>}
            </article>
          ))}
          {!notifications.length && <p>No notifications.</p>}
        </div>
      </Panel>
    </div>
  );
}

export function HelpSupportPage() {
  const [tickets, setTickets] = useState([]);
  const [message, setMessage] = useState('');
  useEffect(() => {
    organisationGet('/organisation/support-tickets/').then(setTickets).catch(() => setTickets([]));
  }, []);
  async function createTicket(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await organisationWrite('post', '/organisation/support-tickets/', {
      category: form.get('category'),
      subject: form.get('subject'),
      description: form.get('description'),
    }).then(() => { setMessage('Support ticket created.'); organisationGet('/organisation/support-tickets/').then(setTickets); }).catch((error) => setMessage(error.response?.data?.detail || 'Could not create ticket.'));
  }
  return (
    <div className="organisation-page">
      <PageHeader section="Records & Support" title="Help & Support" description="Organisation workspace guidance and support contacts." />
      {message && <div className="organisation-save-note">{message}</div>}
      <div className="organisation-help-grid">
        <Panel title="Tender Creation Help"><p>Use Create New Tender to enter project, equipment, scope, eligibility, commercial and date details.</p></Panel>
        <Panel title="Payment Proof Help"><p>Payment proof submission sets a verification-pending status. Real approval is handled only by an authorised workflow.</p></Panel>
        <Panel title="Support"><dl><dt>Use support tickets</dt><dd>Submit an Organisation-specific ticket below.</dd><dt>Ticket history</dt><dd>Available from the records created here.</dd></dl></Panel>
      </div>
      <Panel title="Contact NLETA">
        <div className="organisation-contact-details">
          <div><strong>Phone</strong>{nletaContactDetails.phoneNumbers.map((phone) => <a href={phone.href} key={phone.href}>{phone.display}</a>)}</div>
          <div><strong>Email</strong>{nletaContactDetails.emails.map((email) => <a href={email.href} key={email.href}>{email.display}</a>)}</div>
          <div><strong>Address</strong><span>{nletaContactDetails.address}</span></div>
          <div><strong>Follow NLETA</strong>{nletaContactDetails.socialLinks.map((social) => <a href={social.href} key={social.href} target="_blank" rel="noreferrer">{social.label}</a>)}</div>
        </div>
      </Panel>
      <Panel title="Create Support Ticket">
        <form className="organisation-form-grid organisation-form-grid--panel" onSubmit={createTicket}>
          <label className="organisation-field"><span>Category</span><select name="category"><option>Tender Creation</option><option>Payment</option><option>Bid Management</option><option>Technical Support</option></select></label>
          <label className="organisation-field"><span>Subject</span><input name="subject" required /></label>
          <label className="organisation-field organisation-field--wide"><span>Description</span><textarea name="description" rows="5" required /></label>
          <button type="submit" className="organisation-primary-action organisation-inline-button">Create Ticket</button>
        </form>
      </Panel>
      <Panel title="My Tickets">
        {tickets.length ? tickets.map((ticket) => <p key={ticket.id}>{ticket.subject} — {ticket.status}</p>) : <p>No support tickets.</p>}
      </Panel>
    </div>
  );
}
