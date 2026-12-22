import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import { FiCheck, FiChevronRight, FiDownload, FiEye, FiPlus, FiTrash2, FiUploadCloud } from 'react-icons/fi';
import { useNavigate } from 'react-router-dom';
import { organisationGet, organisationUpload, organisationWrite } from '../../shared/auth/organisationApi';
import { useAuth } from '../../shared/auth/AuthContext';
import { nletaContactDetails } from '../../shared/config/contactDetails';
import boqTemplateUrl from '../../documents/NLETA_BOQ.xls?url';
import nitTemplateUrl from '../../documents/NLETA - Notice Inviting Tender (NIT) Form.docx?url';
import scopeOfWorkTemplateUrl from '../../documents/NLETA_Scope_of_Work.docx?url';
import technicalSpecificationsTemplateUrl from '../../documents/NLETA_Technical_Specifications.docx?url';
import tenderTermsTemplateUrl from '../../documents/NLETA_Tender_Terms_and_Conditions.docx?url';
import MandatoryDocumentsModal from '../components/MandatoryDocumentsModal';

const steps = [
  'Organisation Details',
  'Tender Details',
  'Upload Documents',
  'Review & Submit',
];

const tenderCategories = [
  'Lift Annual Maintenance',
  'Escalator Maintenance',
  'Lift Installation',
  'Lift Modernisation',
  'Safety Inspection / Audit',
  'Car Stacker',
  'Scissor Lift',
  'Hydraulic Lift',
  'Moving Walk',
  'Travelator',
  'Other',
];

const tenderTypes = ['Open Tender', 'RWA Tender', 'Government Tender'];
const workTypes = ['AMC / CAMC', 'Installation', 'Modernization', 'Supply', 'Other'];
const NIT_TEMPLATE_FILENAME = 'NLETA - Notice Inviting Tender (NIT) Form.docx';
const indianStatesAndTerritories = [
  'Andhra Pradesh',
  'Arunachal Pradesh',
  'Assam',
  'Bihar',
  'Chhattisgarh',
  'Goa',
  'Gujarat',
  'Haryana',
  'Himachal Pradesh',
  'Jharkhand',
  'Karnataka',
  'Kerala',
  'Madhya Pradesh',
  'Maharashtra',
  'Manipur',
  'Meghalaya',
  'Mizoram',
  'Nagaland',
  'Odisha',
  'Punjab',
  'Rajasthan',
  'Sikkim',
  'Tamil Nadu',
  'Telangana',
  'Tripura',
  'Uttar Pradesh',
  'Uttarakhand',
  'West Bengal',
  'Andaman and Nicobar Islands',
  'Chandigarh',
  'Dadra and Nagar Haveli and Daman and Diu',
  'Delhi',
  'Jammu and Kashmir',
  'Ladakh',
  'Lakshadweep',
  'Puducherry',
];
const indianStateAliases = {
  AN: 'Andaman and Nicobar Islands',
  AP: 'Andhra Pradesh',
  AR: 'Arunachal Pradesh',
  AS: 'Assam',
  BR: 'Bihar',
  CH: 'Chandigarh',
  CT: 'Chhattisgarh',
  DD: 'Dadra and Nagar Haveli and Daman and Diu',
  DL: 'Delhi',
  GA: 'Goa',
  GJ: 'Gujarat',
  HR: 'Haryana',
  HP: 'Himachal Pradesh',
  JH: 'Jharkhand',
  JK: 'Jammu and Kashmir',
  KA: 'Karnataka',
  KL: 'Kerala',
  LD: 'Lakshadweep',
  MH: 'Maharashtra',
  ML: 'Meghalaya',
  MN: 'Manipur',
  MP: 'Madhya Pradesh',
  MZ: 'Mizoram',
  NL: 'Nagaland',
  OD: 'Odisha',
  OR: 'Odisha',
  PB: 'Punjab',
  PY: 'Puducherry',
  RJ: 'Rajasthan',
  SK: 'Sikkim',
  TG: 'Telangana',
  TN: 'Tamil Nadu',
  TS: 'Telangana',
  TR: 'Tripura',
  UK: 'Uttarakhand',
  UP: 'Uttar Pradesh',
  UT: 'Uttarakhand',
  WB: 'West Bengal',
};
const tenderDocumentRequirements = [
  { id: 'nit', category: 'NIT', title: 'Notice Inviting Tender (NIT)', required: true, accept: '.pdf,application/pdf', allowExcel: false, templateUrl: nitTemplateUrl, templateFilename: NIT_TEMPLATE_FILENAME },
  { id: 'tender-document', category: 'Tender Document', title: 'Tender Document / Terms & Conditions', required: true, accept: '.pdf,application/pdf', allowExcel: false, templateUrl: tenderTermsTemplateUrl, templateFilename: 'NLETA_Tender_Terms_and_Conditions.docx' },
  { id: 'boq', category: 'BOQ', title: 'Bill of Quantities (BOQ) / Price Schedule', required: true, accept: '.pdf,.xls,.xlsx,application/pdf,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', allowExcel: true, templateUrl: boqTemplateUrl, templateFilename: 'NLETA_BOQ.xls' },
  { id: 'technical-specifications', category: 'Technical Specifications', title: 'Technical Specifications', required: true, accept: '.pdf,application/pdf', allowExcel: false, templateUrl: technicalSpecificationsTemplateUrl, templateFilename: 'NLETA_Technical_Specifications.docx' },
  { id: 'scope-of-work', category: 'Scope of Work', title: 'Scope of Work', required: false, accept: '.pdf,application/pdf', allowExcel: false, templateUrl: scopeOfWorkTemplateUrl, templateFilename: 'NLETA_Scope_of_Work.docx' },
  { id: 'drawings', category: 'Drawings', title: 'Drawings / Layout / GAD (if any)', required: false, accept: '.pdf,application/pdf', allowExcel: false },
  { id: 'supporting-documents', category: 'Supporting Documents', title: 'Other Supporting Documents (Annexure, Formats, etc.)', required: false, accept: '.pdf,application/pdf', allowExcel: false },
];

const requiredTenderFields = [
  'tender_title',
  'work_category',
  'tender_type',
  'description',
  'estimated_value',
  'emd_amount',
  'publication_date',
  'bid_submission_start',
  'bid_submission_deadline',
  'technical_bid_opening',
  'financial_bid_opening',
  'site_address',
];

const organisationProfileFields = [
  'organisation_type',
  'organisation_name',
  'authorised_representative',
  'designation',
  'state',
  'district',
  'registered_address',
  'mobile_number',
  'official_email',
];

const tenderDraftStoragePrefix = 'nleta:organisation:tender-create-draft:v1:';

function getOrganisationDetails(profile) {
  return Object.fromEntries(
    organisationProfileFields.map((field) => [field, profile?.[field] || '']),
  );
}

function createTenderDocumentRows() {
  return tenderDocumentRequirements.map((document) => ({
    ...document,
    file: null,
    uploadedAttachmentId: null,
    additional: false,
  }));
}

function collectDraftFields(form) {
  const fields = {};
  for (const [name, value] of new FormData(form).entries()) {
    if (typeof value !== 'string') continue;
    if (!fields[name]) fields[name] = [];
    fields[name].push(value);
  }
  return fields;
}

function restoreDraftFields(form, fields) {
  Array.from(form.elements).forEach((field) => {
    if (!field.name) return;
    const values = Array.isArray(fields[field.name]) ? fields[field.name].map(String) : [];
    if (field.type === 'checkbox' || field.type === 'radio') {
      field.checked = values.includes(field.value);
    } else if (values.length) {
      field.value = values[0];
    }
  });
}

function formatFileSize(file) {
  if (!file) return '';
  return file.size < 1024 * 1024
    ? `${Math.max(1, Math.round(file.size / 1024))} KB`
    : `${(file.size / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('en-IN');
}

function getTenderReferencePreview(organisationName, tenders, now = new Date()) {
  const words = String(organisationName || '').match(/[\p{L}\p{N}]+/gu) || [];
  const initials = words.map((word) => word[0].toLocaleUpperCase()).join('') || 'ORG';
  const dateParts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).formatToParts(now);
  const dateSuffix = ['day', 'month', 'year']
    .map((part) => dateParts.find((item) => item.type === part)?.value || '')
    .join('');
  const prefix = `${initials}${dateSuffix}`;
  const sequence = tenders.reduce((highest, tender) => {
    const reference = String(tender.tender_reference || '');
    if (!reference.startsWith(prefix)) return highest;
    const suffix = reference.slice(prefix.length);
    return /^\d+$/.test(suffix) ? Math.max(highest, Number(suffix)) : highest;
  }, 0) + 1;
  const previousTender = [...tenders].sort((first, second) => (
    (Date.parse(second.created_at || second.updated_at || '') || 0)
    - (Date.parse(first.created_at || first.updated_at || '') || 0)
  ))[0];

  return {
    previousReference: previousTender?.tender_reference || '',
    nextReference: `${prefix}${String(sequence).padStart(2, '0')}`,
  };
}

function getTenderFileError(file, documentType) {
  const acceptedTypes = new Set(['application/pdf']);
  if (documentType.allowExcel) {
    acceptedTypes.add('application/vnd.ms-excel');
    acceptedTypes.add('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  }
  if (!acceptedTypes.has(file.type)) {
    return documentType.allowExcel
      ? 'Choose a PDF or Excel file for the BOQ.'
      : 'Choose a PDF file for this document.';
  }
  if (file.size > 10 * 1024 * 1024) return 'Each document must be 10 MB or smaller.';
  return '';
}

function getScheduleError(data) {
  const dateRules = [
    ['bid_submission_start', 'bid_submission_deadline', 'Bid end date and time must be after the bid start date and time.'],
    ['bid_submission_deadline', 'technical_bid_opening', 'Technical bid opening cannot precede the bid end date and time.'],
    ['technical_bid_opening', 'financial_bid_opening', 'Financial bid opening cannot precede technical bid opening.'],
  ];

  for (const [earlierName, laterName, message] of dateRules) {
    const earlier = data.get(earlierName);
    const later = data.get(laterName);
    if (!earlier || !later) continue;
    const earlierTime = Date.parse(earlier);
    const laterTime = Date.parse(later);
    if (Number.isFinite(earlierTime) && Number.isFinite(laterTime) && laterTime < earlierTime) {
      return { field: laterName, message };
    }
    if (
      earlierName === 'bid_submission_start'
      && Number.isFinite(earlierTime)
      && Number.isFinite(laterTime)
      && laterTime === earlierTime
    ) {
      return { field: laterName, message };
    }
  }
  return null;
}

function getApiErrorMessage(error) {
  const responseData = error.response?.data;
  if (typeof responseData?.detail === 'string') return responseData.detail;
  if (!responseData || typeof responseData !== 'object') return '';
  return Object.entries(responseData)
    .flatMap(([field, value]) => {
      const label = field.replace(/_/g, ' ');
      return (Array.isArray(value) ? value : [value])
        .filter((message) => typeof message === 'string')
        .map((message) => `${label}: ${message}`);
    })
    .join(' ');
}

export default function CreateNewTenderPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const formRef = useRef(null);
  const nextAdditionalDocumentId = useRef(0);
  const organisationDetailsTouched = useRef(false);
  const [step, setStep] = useState(0);
  const [visitedSteps, setVisitedSteps] = useState([0]);
  const [formRevision, setFormRevision] = useState(0);
  const [isDraftReady, setIsDraftReady] = useState(false);
  const [draftStatus, setDraftStatus] = useState('Loading saved draft…');
  const [saved, setSaved] = useState('');
  const [saveError, setSaveError] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);
  const [isChoosingPublicationPath, setIsChoosingPublicationPath] = useState(false);
  const [isConsultancyDetails, setIsConsultancyDetails] = useState(false);
  const [contactCopyMessage, setContactCopyMessage] = useState('');
  const [tenderId, setTenderId] = useState(null);
  const [tenderReference, setTenderReference] = useState('');
  const [organisationProfile, setOrganisationProfile] = useState(null);
  const [organisationDetails, setOrganisationDetails] = useState(getOrganisationDetails);
  const [isCustomDistrict, setIsCustomDistrict] = useState(false);
  const [existingTenders, setExistingTenders] = useState([]);
  const [isLoadingTenderHistory, setIsLoadingTenderHistory] = useState(true);
  const [tenderHistoryError, setTenderHistoryError] = useState('');
  const [organisationRequiredDocuments, setOrganisationRequiredDocuments] = useState([]);
  const [organisationDocumentsComplete, setOrganisationDocumentsComplete] = useState(false);
  const [organisationDocumentCheckError, setOrganisationDocumentCheckError] = useState('');
  const [isCheckingOrganisationDocuments, setIsCheckingOrganisationDocuments] = useState(false);
  const [showDocumentModal, setShowDocumentModal] = useState(false);
  const [isSavingOrganisationDetails, setIsSavingOrganisationDetails] = useState(false);
  const [tenderDocuments, setTenderDocuments] = useState(createTenderDocumentRows);
  const draftKey = user?.id ? `${tenderDraftStoragePrefix}${user.id}` : '';

  const loadOrganisationProfile = useCallback(async (isRequestActive = () => true) => {
    if (isRequestActive()) setIsCheckingOrganisationDocuments(true);
    try {
      const profile = await organisationGet('/organisation/profile/');
      if (!isRequestActive()) return false;
      setOrganisationProfile(profile);
      if (!organisationDetailsTouched.current) {
        setOrganisationDetails(getOrganisationDetails(profile));
      }
      setOrganisationRequiredDocuments(profile.required_documents || []);
      setOrganisationDocumentsComplete(Boolean(profile.documents_complete));
      setOrganisationDocumentCheckError('');
      if (!profile.documents_complete) setShowDocumentModal(true);
      return true;
    } catch (error) {
      if (isRequestActive()) {
        setOrganisationDocumentCheckError(
          error.response?.data?.detail || 'Could not verify required organisation documents.',
        );
      }
      return false;
    } finally {
      if (isRequestActive()) setIsCheckingOrganisationDocuments(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    let retryTimer;
    const verifyProfile = async () => {
      const loaded = await loadOrganisationProfile(() => active);
      if (!loaded && active) {
        retryTimer = window.setTimeout(
          () => loadOrganisationProfile(() => active),
          1000,
        );
      }
    };
    verifyProfile();
    return () => {
      active = false;
      window.clearTimeout(retryTimer);
    };
  }, [loadOrganisationProfile]);

  useEffect(() => {
    let active = true;
    organisationGet('/organisation/tenders/')
      .then((tenders) => {
        if (!Array.isArray(tenders)) {
          throw new Error('Tender history response was not a list.');
        }
        if (active) setExistingTenders(tenders);
      })
      .catch(() => {
        if (active) {
          setTenderHistoryError('Previous tender number could not be loaded. The portal will assign the actual reference when saved.');
        }
      })
      .finally(() => {
        if (active) setIsLoadingTenderHistory(false);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!draftKey) {
      setDraftStatus('Draft auto-saves in this browser.');
      setIsDraftReady(true);
      return undefined;
    }

    let active = true;
    let frame = 0;
    try {
      const serializedDraft = window.localStorage.getItem(draftKey);
      if (!serializedDraft) {
        setDraftStatus('Draft auto-saves in this browser.');
        setIsDraftReady(true);
        return undefined;
      }
      const draft = JSON.parse(serializedDraft);
      if (![1, 2, 3].includes(draft?.version) || !draft.fields || typeof draft.fields !== 'object') {
        throw new Error('The saved draft format is not supported.');
      }
      if (Number.isInteger(draft.step) && draft.step >= 0 && draft.step < steps.length) {
        setStep(draft.step);
      }
      if (Array.isArray(draft.visitedSteps)) {
        setVisitedSteps([...new Set(draft.visitedSteps.filter(
          (index) => Number.isInteger(index) && index >= 0 && index < steps.length,
        ))]);
      }
      const restoredOrganisationDetails = Object.fromEntries(
        organisationProfileFields.map((field) => [
          field,
          String(draft.fields[field]?.[0] || ''),
        ]),
      );
      if (organisationProfileFields.some((field) => restoredOrganisationDetails[field])) {
        organisationDetailsTouched.current = true;
        setOrganisationDetails(restoredOrganisationDetails);
      }
      setDraftStatus('Restoring saved draft…');
      frame = window.requestAnimationFrame(() => {
        if (!active || !formRef.current) return;
        restoreDraftFields(formRef.current, draft.fields);
        setFormRevision((revision) => revision + 1);
        setDraftStatus('Saved draft restored. Changes auto-save in this browser.');
        setIsDraftReady(true);
      });
    } catch (error) {
      setDraftStatus(`Could not restore saved draft: ${error.message}`);
      setIsDraftReady(true);
    }

    return () => {
      active = false;
      window.cancelAnimationFrame(frame);
    };
  }, [draftKey]);

  const storeDraft = useCallback(() => {
    if (!draftKey || !formRef.current) {
      throw new Error('The organisation session is unavailable.');
    }
    window.localStorage.setItem(draftKey, JSON.stringify({
      version: 3,
      savedAt: new Date().toISOString(),
      fields: collectDraftFields(formRef.current),
      step,
      visitedSteps,
    }));
  }, [draftKey, step, visitedSteps]);

  useEffect(() => {
    if (!isDraftReady || !draftKey || !formRef.current) return;
    try {
      storeDraft();
    } catch (error) {
      setDraftStatus(`Could not auto-save draft: ${error.message}`);
    }
  }, [draftKey, formRevision, isDraftReady, step, storeDraft, visitedSteps]);

  function saveDraft() {
    try {
      storeDraft();
      setDraftStatus('Draft saved in this browser.');
    } catch (error) {
      setDraftStatus(`Could not save draft: ${error.message}`);
    }
  }

  function markFormChanged() {
    setFormRevision((revision) => revision + 1);
  }

  function updateOrganisationDetail(field, value) {
    organisationDetailsTouched.current = true;
    setOrganisationDetails((current) => ({ ...current, [field]: value }));
  }

  function visitStep(nextStep) {
    setStep(nextStep);
    setVisitedSteps((visited) => visited.includes(nextStep) ? visited : [...visited, nextStep]);
  }

  function getStepError(index) {
    if (index === 0) {
      if (!organisationProfile) {
        return { message: 'Could not load the Organisation profile. Retry the profile check before continuing.' };
      }
      for (const name of organisationProfileFields) {
        const field = formRef.current?.elements.namedItem(name);
        if (!field || !field.checkValidity() || !String(field.value || '').trim()) {
          return {
            field: name,
            message: field?.validationMessage || `Complete the required ${name.replace(/_/g, ' ')} field.`,
          };
        }
      }
      return null;
    }
    if (!formRef.current) return { message: 'The tender form is not ready yet.' };
    const form = formRef.current;
    const data = new FormData(form);

    if (index === 1) {
      for (const name of requiredTenderFields) {
        const field = form.elements.namedItem(name);
        if (!field || !field.checkValidity() || !String(data.get(name) || '').trim()) {
          return {
            field: name,
            message: field?.validationMessage || `Complete the required ${name.replace(/_/g, ' ')} field.`,
          };
        }
      }
      const scheduleError = getScheduleError(data);
      if (scheduleError) return scheduleError;
    }
    if (index === 2) {
      const missingDocument = tenderDocuments.find((document) => (
        document.required && !document.file && !document.uploadedAttachmentId
      ));
      if (missingDocument) {
        return { message: `Upload the required ${missingDocument.title} document.` };
      }
    }
    if (index === 3 && !data.get('terms_confirmation')) {
      return { field: 'terms_confirmation', message: 'Confirm the declaration before submitting.' };
    }
    return null;
  }

  function isStepComplete(index) {
    return !getStepError(index);
  }

  function validateStep(index) {
    const error = getStepError(index);
    if (!error) return true;
    setSaved(error.message);
    setSaveError(true);
    if (error.field) {
      window.requestAnimationFrame(() => formRef.current?.elements.namedItem(error.field)?.focus());
    }
    return false;
  }

  async function goNext(event) {
    event?.preventDefault();
    if (!validateStep(step)) return;
    if (step === 0 && !(await saveOrganisationDetails())) return;
    setSaved('');
    setSaveError(false);
    if (step < steps.length - 1) visitStep(step + 1);
  }

  function validateTenderForSubmission() {
    for (let index = 0; index < steps.length; index += 1) {
      if (!validateStep(index)) {
        visitStep(index);
        if (index === 0 && !organisationDocumentsComplete) setShowDocumentModal(true);
        return false;
      }
    }
    if (!organisationDocumentsComplete) {
      setShowDocumentModal(true);
      setSaved('Complete the required organisation profile documents before submitting a tender.');
      setSaveError(true);
      return false;
    }
    return true;
  }

  async function showPublicationOptions() {
    if (!validateTenderForSubmission()) return;
    if (!(await saveOrganisationDetails())) return;
    setSaved('');
    setSaveError(false);
    setIsConsultancyDetails(false);
    setIsChoosingPublicationPath(true);
  }

  function chooseTenderDocument(id, file) {
    if (!file) return;
    const documentType = tenderDocuments.find((document) => document.id === id);
    const error = documentType ? getTenderFileError(file, documentType) : 'This document row is unavailable.';
    if (error) {
      setSaved(error);
      setSaveError(true);
      return;
    }
    setTenderDocuments((documents) => documents.map((document) => (
      document.id === id ? { ...document, file, uploadedAttachmentId: null } : document
    )));
    setSaved('');
    setSaveError(false);
  }

  function previewTenderDocument(file) {
    if (!file) return;
    const objectUrl = URL.createObjectURL(file);
    const previewLink = document.createElement('a');
    previewLink.href = objectUrl;
    previewLink.target = '_blank';
    previewLink.rel = 'noopener noreferrer';
    previewLink.click();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
  }

  function downloadTenderDocument(file) {
    if (!file) return;
    const objectUrl = URL.createObjectURL(file);
    const downloadLink = document.createElement('a');
    downloadLink.href = objectUrl;
    downloadLink.download = file.name;
    document.body.appendChild(downloadLink);
    downloadLink.click();
    downloadLink.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
  }

  async function saveOrganisationDetails() {
    if (!organisationProfile || !formRef.current) {
      setSaved('Could not save Organisation Details because the profile is unavailable.');
      setSaveError(true);
      return false;
    }

    const formData = new FormData(formRef.current);
    const changes = Object.fromEntries(
      organisationProfileFields
        .map((field) => [field, String(formData.get(field) || '').trim()])
        .filter(([field, value]) => value !== String(organisationProfile[field] || '')),
    );
    if (!Object.keys(changes).length) return true;

    setIsSavingOrganisationDetails(true);
    try {
      const updatedProfile = await organisationWrite('patch', '/organisation/profile/', changes);
      setOrganisationProfile(updatedProfile);
      setOrganisationDetails(getOrganisationDetails(updatedProfile));
      window.dispatchEvent(new CustomEvent('organisation-profile-updated', { detail: updatedProfile }));
      return true;
    } catch (error) {
      setSaved(getApiErrorMessage(error) || 'Could not save Organisation Details.');
      setSaveError(true);
      return false;
    } finally {
      setIsSavingOrganisationDetails(false);
    }
  }

  function addSupportingDocument() {
    nextAdditionalDocumentId.current += 1;
    setTenderDocuments((documents) => [...documents, {
      id: `additional-${nextAdditionalDocumentId.current}`,
      category: 'Supporting Documents',
      title: 'Other Supporting Documents (Annexure, Formats, etc.)',
      required: false,
      accept: '.pdf,application/pdf',
      allowExcel: false,
      file: null,
      uploadedAttachmentId: null,
      additional: true,
    }]);
  }

  function deleteTenderDocument(document) {
    if (document.additional) {
      setTenderDocuments((documents) => documents.filter((item) => item.id !== document.id));
      return;
    }
    setTenderDocuments((documents) => documents.map((item) => (
      item.id === document.id ? { ...item, file: null } : item
    )));
  }

  async function copyContactValue(value, label) {
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard access is unavailable.');
      await navigator.clipboard.writeText(value);
      setContactCopyMessage(`${label} copied.`);
    } catch {
      setContactCopyMessage(`Could not copy ${label.toLowerCase()}. Select the text to copy it.`);
    }
  }

  async function publishTender() {
    if (!validateTenderForSubmission()) {
      setIsChoosingPublicationPath(false);
      return;
    }
    if (!(await saveOrganisationDetails())) {
      setIsChoosingPublicationPath(false);
      return;
    }

    const data = new FormData(formRef.current);
    const tenderTitle = String(data.get('tender_title') || '').trim();
    const siteAddress = String(data.get('site_address') || '').trim();
    const profileLocation = [
      data.get('state'),
      data.get('district'),
    ].filter(Boolean).join(', ');
    const selectedWorkTypes = data.getAll('type_of_work').map(String).filter(Boolean);
    const scopeDescription = String(data.get('description') || '').trim();
    const payload = {
      tender_title: tenderTitle,
      work_category: data.get('work_category') || '',
      tender_type: data.get('tender_type') || '',
      description: scopeDescription,
      project_name: tenderTitle,
      project_location: profileLocation || siteAddress,
      site_address: siteAddress,
      contact_person: data.get('authorised_representative') || '',
      contact_email: data.get('official_email') || '',
      contact_number: data.get('mobile_number') || '',
      scope_category: selectedWorkTypes.join(', '),
      detailed_work_description: scopeDescription,
      estimated_value: data.get('estimated_value') || null,
      emd_amount: data.get('emd_amount') || null,
      tender_fee: data.get('tender_fee') || null,
      publication_date: data.get('publication_date') || null,
      bid_submission_start: data.get('bid_submission_start') || null,
      bid_submission_deadline: data.get('bid_submission_deadline') || null,
      technical_bid_opening: data.get('technical_bid_opening') || null,
      financial_bid_opening: data.get('financial_bid_opening') || null,
      terms_confirmed: data.get('terms_confirmation') === 'on',
    };

    setIsPublishing(true);
    try {
      const created = tenderId
        ? await organisationWrite('patch', `/organisation/tenders/${tenderId}/`, payload)
        : await organisationWrite('post', '/organisation/tenders/', payload);
      setTenderId(created.id);
      setTenderReference(created.tender_reference || '');

      for (const tenderDocument of tenderDocuments) {
        if (!tenderDocument.file || tenderDocument.uploadedAttachmentId) continue;
        const uploadData = new FormData();
        uploadData.append('title', tenderDocument.title);
        uploadData.append('category', tenderDocument.category);
        uploadData.append('file', tenderDocument.file);
        const uploaded = await organisationUpload(
          `/organisation/tenders/${created.id}/attachments/`,
          uploadData,
        );
        setTenderDocuments((documents) => documents.map((document) => (
          document.id === tenderDocument.id
            ? { ...document, uploadedAttachmentId: uploaded.id }
            : document
        )));
      }

      await organisationWrite('post', `/organisation/tenders/${created.id}/submit/`, {});
      if (draftKey) {
        try {
          window.localStorage.removeItem(draftKey);
        } catch (error) {
          setDraftStatus(`Tender submitted, but its saved browser draft could not be cleared: ${error.message}`);
        }
      }
      navigate(`/organisation/payment?tender=${created.id}`);
    } catch (error) {
      setIsChoosingPublicationPath(false);
      if (error.response?.data?.code === 'required_documents_missing') {
        setOrganisationRequiredDocuments(error.response.data.required_documents || []);
        setShowDocumentModal(true);
      }
      setSaved(getApiErrorMessage(error) || 'Could not publish the tender or continue to payment.');
      setSaveError(true);
    } finally {
      setIsPublishing(false);
    }
  }

  const reviewData = formRef.current ? new FormData(formRef.current) : null;
  const reviewValue = (name, fallback = '—') => {
    const value = reviewData?.get(name);
    return String(value || '').trim() || fallback;
  };
  const organisationFields = [
    ['Organisation Type', 'organisation_type', 'select'],
    ['Organisation / Society Name', 'organisation_name', 'text'],
    ['Contact Person Name', 'authorised_representative', 'text'],
    ['Designation', 'designation', 'text'],
    ['State', 'state', 'state'],
    ['City / District', 'district', 'district'],
    ['Complete Address', 'registered_address', 'text'],
    ['Mobile Number', 'mobile_number', 'tel'],
    ['Email ID', 'official_email', 'email'],
  ];
  const currentState = organisationDetails.state;
  const currentStateLabel = indianStateAliases[currentState] || currentState;
  const stateOptions = indianStatesAndTerritories.map((state) => ({
    value: state === currentStateLabel ? currentState : state,
    label: state,
  }));
  if (currentState && !stateOptions.some((state) => state.value === currentState)) {
    stateOptions.push({ value: currentState, label: currentStateLabel });
  }
  const districtOptions = organisationDetails.district ? [organisationDetails.district] : [];
  const referencePreview = organisationProfile && !isLoadingTenderHistory && !tenderHistoryError
    ? getTenderReferencePreview(organisationDetails.organisation_name, existingTenders)
    : null;
  const displayedTenderReference = tenderReference || referencePreview?.nextReference || '';
  const activeDocuments = tenderDocuments.filter((document) => document.file || document.uploadedAttachmentId);

  return (
    <div className="organisation-page">
      <div className="organisation-create-form-view organisation-tender-create" hidden={isChoosingPublicationPath}>
        <div className="organisation-page-heading organisation-page-heading--form">
          <div>
            <nav className="organisation-breadcrumb" aria-label="Breadcrumb">
              <span>Tender Management</span><b>/</b><strong>Create New Tender</strong>
            </nav>
            <h1>Create New Tender</h1>
            <p>Complete the four stages to submit your tender.</p>
            <p className="organisation-form-hint" role="status">{draftStatus}</p>
          </div>
        </div>

        {saved && (
          <div className={`organisation-save-note${saveError ? ' organisation-save-note--error' : ''}`} role={saveError ? 'alert' : 'status'}>
            {saved}
          </div>
        )}
        {organisationDocumentCheckError && (
          <div className="organisation-save-note organisation-save-note--error" role="alert">
            <span>{organisationDocumentCheckError}</span>
            <button
              type="button"
              className="organisation-secondary-action"
              onClick={() => loadOrganisationProfile()}
              disabled={isCheckingOrganisationDocuments}
            >
              {isCheckingOrganisationDocuments ? 'Checking…' : 'Retry document check'}
            </button>
          </div>
        )}

        <div className="organisation-stepper organisation-stepper--four" aria-label="Tender form progress">
          {steps.map((label, index) => {
            const complete = index < step && isStepComplete(index);
            return (
              <Fragment key={label}>
                <button
                  type="button"
                  className={`${index === step ? 'active' : ''} ${complete ? 'complete' : ''}`}
                  aria-current={index === step ? 'step' : undefined}
                  onClick={() => visitStep(index)}
                >
                  <span>{complete ? <FiCheck aria-hidden="true" /> : index + 1}</span>
                  <small>{label}</small>
                </button>
                {index < steps.length - 1 && <FiChevronRight className="organisation-stepper-arrow" aria-hidden="true" />}
              </Fragment>
            );
          })}
        </div>

        <form
          className="organisation-form"
          ref={formRef}
          noValidate
          onSubmit={goNext}
          onInput={markFormChanged}
          onChange={markFormChanged}
        >
          <section className="organisation-form-section">
            <div className={`organisation-form-section-heading${step === 2 ? ' organisation-form-section-heading--upload' : ''}`}>
              <span>{step === 2 ? 'Step 3:' : `Step ${step + 1} of ${steps.length}`}</span>
              <h2>{step === 2 ? 'Upload Tender Documents' : steps[step]}</h2>
            </div>

            <div className="organisation-form-step organisation-profile-summary-step" hidden={step !== 0}>
              <div className="organisation-tender-create-grid">
                {organisationFields.map(([label, name, type]) => (
                  <label className="organisation-field" key={label}>
                    <span>{label} <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                    {type === 'select' ? (
                      <select
                        name={name}
                        value={organisationDetails[name]}
                        required
                        onChange={(event) => updateOrganisationDetail(name, event.target.value)}
                      >
                        <option value="" disabled>Select organisation type</option>
                        <option value="rwa">RWA / Housing Society</option>
                        <option value="government">Government Department</option>
                        <option value="educational">Educational Institution</option>
                        <option value="commercial">Commercial / Private Organisation</option>
                        <option value="other">Other Eligible Institution</option>
                      </select>
                    ) : type === 'state' ? (
                      <select
                        name={name}
                        value={organisationDetails[name]}
                        required
                        onChange={(event) => {
                          const selectedState = event.target.value;
                          if (selectedState !== organisationDetails.state) {
                            updateOrganisationDetail('district', '');
                            setIsCustomDistrict(false);
                          }
                          updateOrganisationDetail(name, selectedState);
                        }}
                      >
                        <option value="" disabled>Select state</option>
                        {stateOptions.map((state) => <option key={state.value} value={state.value}>{state.label}</option>)}
                      </select>
                    ) : type === 'district' ? (
                      <>
                        <select
                          name={isCustomDistrict ? 'district_choice' : name}
                          value={isCustomDistrict ? '__other__' : organisationDetails[name]}
                          required={!isCustomDistrict}
                          onChange={(event) => {
                            if (event.target.value === '__other__') {
                              setIsCustomDistrict(true);
                              return;
                            }
                            setIsCustomDistrict(false);
                            updateOrganisationDetail(name, event.target.value);
                          }}
                        >
                          <option value="" disabled>Select city / district</option>
                          {districtOptions.map((district) => <option key={district} value={district}>{district}</option>)}
                          <option value="__other__">Other / Enter manually</option>
                        </select>
                        {isCustomDistrict && (
                          <input
                            name={name}
                            type="text"
                            value={organisationDetails[name]}
                            required
                            placeholder="Enter city / district"
                            onChange={(event) => updateOrganisationDetail(name, event.target.value)}
                          />
                        )}
                      </>
                    ) : (
                      <input
                        name={name}
                        type={type}
                        value={organisationDetails[name]}
                        required
                        onChange={(event) => updateOrganisationDetail(name, event.target.value)}
                      />
                    )}
                  </label>
                ))}
              </div>
              {!organisationDocumentsComplete && (
                <p className="organisation-profile-summary-warning" role="status">
                  Complete the required organisation profile documents before submitting.
                </p>
              )}
            </div>

            <div className="organisation-form-step" hidden={step !== 1}>
              <div className="organisation-tender-create-grid">
                <label className="organisation-field">
                  <span>Tender Title <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="tender_title" required maxLength="300" placeholder="Enter tender title" />
                </label>
                <label className="organisation-field">
                  <span>Tender Reference No. (if any)</span>
                  <input
                    value={displayedTenderReference}
                    placeholder={isLoadingTenderHistory ? 'Checking the previous tender reference…' : 'Generated by the portal when saved'}
                    readOnly
                  />
                  {referencePreview && (
                    <small className="organisation-tender-reference-preview">
                      {referencePreview.previousReference
                        ? `Previous tender: ${referencePreview.previousReference} · `
                        : 'No previous tender found · '}
                      Expected next: {referencePreview.nextReference}. Final reference is confirmed when saved.
                    </small>
                  )}
                  {tenderHistoryError && (
                    <small className="organisation-tender-reference-preview is-error" role="status">
                      {tenderHistoryError}
                    </small>
                  )}
                </label>
                <label className="organisation-field">
                  <span>Tender Category <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <select name="work_category" required defaultValue="">
                    <option value="" disabled>Select tender category</option>
                    {tenderCategories.map((category) => <option key={category} value={category}>{category}</option>)}
                  </select>
                </label>
                <label className="organisation-field">
                  <span>Tender Type <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <select name="tender_type" required defaultValue="">
                    <option value="" disabled>Select tender type</option>
                    {tenderTypes.map((type) => <option key={type} value={type}>{type}</option>)}
                  </select>
                </label>
                <fieldset className="organisation-tender-create-work-types">
                  <legend>Type of Work:</legend>
                  <div>
                    {workTypes.map((type) => (
                      <label key={type}>
                        <input type="checkbox" name="type_of_work" value={type} />
                        <span>{type}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
                <label className="organisation-field organisation-field--wide">
                  <span>Brief Scope of Work / Description <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <textarea name="description" rows="4" required placeholder="Enter the brief scope of work and description" />
                </label>
                <label className="organisation-field">
                  <span>Estimated Cost (₹) <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="estimated_value" type="number" min="0.01" step="0.01" required />
                </label>
                <label className="organisation-field">
                  <span>EMD Amount (₹) <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="emd_amount" type="number" min="0" step="0.01" required />
                </label>
                <label className="organisation-field">
                  <span>Tender Document Fee (₹)</span>
                  <input name="tender_fee" type="number" min="0" step="0.01" />
                </label>
                <label className="organisation-field">
                  <span>Tender Publishing Date <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="publication_date" type="datetime-local" required />
                </label>
                <label className="organisation-field">
                  <span>Bid Start Date &amp; Time <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="bid_submission_start" type="datetime-local" required />
                </label>
                <label className="organisation-field">
                  <span>Bid End Date &amp; Time <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="bid_submission_deadline" type="datetime-local" required />
                </label>
                <label className="organisation-field">
                  <span>Technical Bid Opening <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="technical_bid_opening" type="datetime-local" required />
                </label>
                <label className="organisation-field">
                  <span>Financial Bid Opening <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <input name="financial_bid_opening" type="datetime-local" required />
                </label>
                <label className="organisation-field organisation-field--wide">
                  <span>Location / Site Address <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                  <textarea name="site_address" rows="3" required placeholder="Enter location / site address" />
                </label>
              </div>
            </div>

            <div className="organisation-form-step organisation-upload-step" hidden={step !== 2}>
              <div className="organisation-upload-layout">
                <div>
                  <div className="organisation-upload-table-wrap">
                    <table className="organisation-upload-table organisation-tender-create-upload-table">
                      <thead>
                        <tr>
                          <th scope="col">Sl. No.</th>
                          <th scope="col">Document Type</th>
                          <th scope="col">Mandatory</th>
                          <th scope="col">Upload File (PDF only)</th>
                          <th scope="col">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {tenderDocuments.map((document, index) => (
                          <tr
                            key={document.id}
                            onDragOver={(event) => event.preventDefault()}
                            onDrop={(event) => {
                              event.preventDefault();
                              chooseTenderDocument(document.id, event.dataTransfer.files?.[0]);
                            }}
                          >
                            <td>{index + 1}</td>
                            <td>
                              <strong>{document.title}</strong>
                              {document.required && <span className="organisation-required-asterisk" aria-label="Required"> *</span>}
                            </td>
                            <td>
                              <div className="organisation-document-requirement">
                                <span className={`organisation-upload-requirement${document.required ? ' is-required' : ''}`}>
                                  {document.required ? 'Yes' : 'No'}
                                </span>
                                {document.templateUrl ? (
                                  <a
                                    className="organisation-document-download"
                                    href={document.templateUrl}
                                    download={document.templateFilename}
                                    aria-label={`Download ${document.title} template`}
                                    title={`Download ${document.title} template`}
                                  >
                                    <FiDownload aria-hidden="true" /> Download
                                  </a>
                                ) : (
                                  <button
                                    type="button"
                                    className="organisation-document-download"
                                    disabled={!document.file}
                                    onClick={() => downloadTenderDocument(document.file)}
                                    aria-label={`Download selected ${document.title} file`}
                                    title="Download selected file"
                                  >
                                    <FiDownload aria-hidden="true" /> Download
                                  </button>
                                )}
                              </div>
                            </td>
                            <td>
                              <label className="organisation-document-file-picker">
                                <input
                                  type="file"
                                  accept={document.accept}
                                  disabled={isPublishing || Boolean(document.uploadedAttachmentId)}
                                  onChange={(event) => {
                                    chooseTenderDocument(document.id, event.target.files?.[0]);
                                    event.target.value = '';
                                  }}
                                />
                                <span><FiUploadCloud aria-hidden="true" /> {document.file ? 'Replace' : 'Choose File / Drag & Drop'}</span>
                              </label>
                              {document.file && (
                                <div className="organisation-selected-document">
                                  <strong>{document.file.name}</strong>
                                  <small>{formatFileSize(document.file)}</small>
                                </div>
                              )}
                            </td>
                            <td>
                              <div className="organisation-upload-actions organisation-upload-status-actions">
                                <button
                                  type="button"
                                  className="organisation-document-action"
                                  disabled={!document.file}
                                  onClick={() => previewTenderDocument(document.file)}
                                  aria-label={`Preview ${document.title}`}
                                  title="View / Preview"
                                >
                                  <FiEye aria-hidden="true" />
                                </button>
                                <button
                                  type="button"
                                  className="organisation-document-action is-remove"
                                  disabled={isPublishing || Boolean(document.uploadedAttachmentId) || (!document.file && !document.additional)}
                                  onClick={() => deleteTenderDocument(document)}
                                  aria-label={`Delete ${document.title}`}
                                  title="Delete"
                                >
                                  <FiTrash2 aria-hidden="true" />
                                </button>
                                {index === tenderDocuments.length - 1 && (
                                  <button
                                    type="button"
                                    className="organisation-tender-create-add-document"
                                    onClick={addSupportingDocument}
                                  >
                                    <FiPlus aria-hidden="true" /> Add More
                                  </button>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                <aside className="organisation-tender-create-upload-panels">
                  <section className="organisation-upload-guidelines">
                    <h3>Upload Guidelines</h3>
                    <ul>
                      <li>Upload clear and readable documents.</li>
                      <li>Maximum 10 MB per file.</li>
                      <li>Mandatory documents are marked in the table.</li>
                      <li>View, replace or delete selected files before submission.</li>
                    </ul>
                  </section>
                  <section className="organisation-upload-guidelines">
                    <h3>Supported Formats</h3>
                    <ul>
                      <li>PDF for all listed document types.</li>
                      <li>Excel (.xls, .xlsx) is also allowed for BOQ / Price Schedule.</li>
                    </ul>
                  </section>
                </aside>
              </div>
              {tenderDocuments.some((document) => document.required && !document.file && !document.uploadedAttachmentId) && (
                <p className="organisation-upload-validation" role="status">
                  Upload all four mandatory tender documents before continuing.
                </p>
              )}
            </div>

            <div className="organisation-form-step organisation-review-step" hidden={step !== 3}>
              <div className="organisation-review-columns">
                <section className="organisation-review-card">
                  <header>
                    <h3>A. Organisation Details</h3>
                    <button type="button" className="organisation-secondary-action" onClick={() => visitStep(0)}>Edit</button>
                  </header>
                  <dl>
                    <div><dt>Organisation Type</dt><dd>{organisationProfile?.organisation_type || '—'}</dd></div>
                    <div><dt>Organisation Name</dt><dd>{organisationProfile?.organisation_name || '—'}</dd></div>
                    <div><dt>State / City</dt><dd>{[organisationProfile?.state, organisationProfile?.district].filter(Boolean).join(' / ') || '—'}</dd></div>
                  </dl>
                </section>

                <section className="organisation-review-card organisation-review-card--wide">
                  <header>
                    <h3>B. Tender Details</h3>
                    <button type="button" className="organisation-secondary-action" onClick={() => visitStep(1)}>Edit</button>
                  </header>
                  <dl>
                    <div><dt>Tender Title</dt><dd>{reviewValue('tender_title')}</dd></div>
                    <div><dt>Tender Reference No.</dt><dd>{displayedTenderReference || 'Generated by the portal when saved'}</dd></div>
                    <div><dt>Tender Type</dt><dd>{reviewValue('tender_type')}</dd></div>
                    <div><dt>Type of Work</dt><dd>{reviewData?.getAll('type_of_work').join(', ') || '—'}</dd></div>
                    <div><dt>Estimated Cost</dt><dd>{reviewValue('estimated_value') === '—' ? '—' : `₹ ${reviewValue('estimated_value')}`}</dd></div>
                    <div><dt>EMD Amount</dt><dd>{reviewValue('emd_amount') === '—' ? '—' : `₹ ${reviewValue('emd_amount')}`}</dd></div>
                    <div><dt>Document Fee</dt><dd>{reviewValue('tender_fee')}</dd></div>
                    <div><dt>Publishing Date</dt><dd>{formatDateTime(reviewValue('publication_date', ''))}</dd></div>
                    <div><dt>Bid Start Date &amp; Time</dt><dd>{formatDateTime(reviewValue('bid_submission_start', ''))}</dd></div>
                    <div><dt>Bid End Date &amp; Time</dt><dd>{formatDateTime(reviewValue('bid_submission_deadline', ''))}</dd></div>
                    <div><dt>Technical Bid Opening</dt><dd>{formatDateTime(reviewValue('technical_bid_opening', ''))}</dd></div>
                    <div><dt>Financial Bid Opening</dt><dd>{formatDateTime(reviewValue('financial_bid_opening', ''))}</dd></div>
                  </dl>
                </section>

                <section className="organisation-review-card organisation-review-card--wide">
                  <header>
                    <h3>C. Uploaded Documents</h3>
                    <button type="button" className="organisation-secondary-action" onClick={() => visitStep(2)}>Edit</button>
                  </header>
                  <div className="organisation-upload-table-wrap">
                    <table className="organisation-upload-table organisation-tender-create-review-table">
                      <thead>
                        <tr><th>Document Name</th><th>File</th><th>Size</th></tr>
                      </thead>
                      <tbody>
                        {activeDocuments.map((document) => (
                          <tr key={document.id}>
                            <td>{document.title}</td>
                            <td>{document.file?.name || 'Uploaded'}</td>
                            <td>{document.file ? formatFileSize(document.file) : '—'}</td>
                          </tr>
                        ))}
                        {!activeDocuments.length && <tr><td colSpan="3">No documents selected.</td></tr>}
                      </tbody>
                    </table>
                  </div>
                </section>

                <section className="organisation-review-checklist organisation-review-card--wide">
                  <h3>Submission Checklist</h3>
                  <ul>
                    {[
                      ['Organisation details completed.', isStepComplete(0)],
                      ['Tender details completed.', isStepComplete(1)],
                      ['All mandatory documents uploaded.', isStepComplete(2)],
                      ['Tender schedule and dates verified.', !getScheduleError(reviewData || new FormData())],
                      ['Estimated cost, EMD and fees added.', Boolean(reviewValue('estimated_value', '') && reviewValue('emd_amount', '') && reviewValue('tender_fee', ''))],
                      ['All information is correct.', isStepComplete(0) && isStepComplete(1) && isStepComplete(2)],
                    ].map(([label, complete]) => (
                      <li className={complete ? 'is-complete' : ''} key={label}>
                        <span>{complete ? <FiCheck aria-hidden="true" /> : '!'}</span>{label}
                      </li>
                    ))}
                  </ul>
                  <label className="organisation-check-confirm organisation-review-declaration">
                    <input type="checkbox" name="terms_confirmation" value="on" required />
                    <span>
                      I hereby declare that the information provided is true and correct to the best of my knowledge. I agree to the NLETA e-Tender Portal Terms &amp; Conditions.
                    </span>
                  </label>
                </section>
              </div>
            </div>
          </section>

          <div className="organisation-form-actions">
            <button type="button" className="organisation-secondary-action" disabled={step === 0 || isPublishing} onClick={() => visitStep(step - 1)}>
              Back
            </button>
            <button type="button" className="organisation-secondary-action" disabled={!isDraftReady || !draftKey || isPublishing} onClick={saveDraft}>
              Save as Draft
            </button>
            {step < steps.length - 1 ? (
              <button type="button" className="organisation-primary-action" disabled={isPublishing || isSavingOrganisationDetails} onClick={goNext}>
                Next <FiChevronRight aria-hidden="true" />
              </button>
            ) : (
              <button
                type="button"
                className="organisation-primary-action"
                disabled={isPublishing || isSavingOrganisationDetails || !organisationDocumentsComplete}
                onClick={showPublicationOptions}
              >
                Submit Tender
              </button>
            )}
          </div>
        </form>

        {showDocumentModal && (
          <MandatoryDocumentsModal
            requiredDocuments={organisationRequiredDocuments}
            onClose={() => setShowDocumentModal(false)}
            onUploadNow={() => {
              setShowDocumentModal(false);
              navigate('/organisation/profile#supporting-documents');
            }}
          />
        )}
      </div>

      {isChoosingPublicationPath && (
        <section className="organisation-publication-choice" aria-labelledby="publication-choice-title">
          {isConsultancyDetails ? (
            <div className="organisation-publication-choice-details">
              <div className="organisation-publication-choice-heading">
                <button
                  type="button"
                  className="organisation-secondary-action"
                  onClick={() => setIsConsultancyDetails(false)}
                  disabled={isPublishing}
                >
                  Back to service choices
                </button>
                <span>Consultancy selected · manual contact</span>
                <h1 id="publication-choice-title">NLETA consultancy support</h1>
                <p>Discuss the project scope and service charges directly with NLETA. Consultancy pricing is not configured for online payment yet; this page does not submit the tender or charge a fee.</p>
              </div>
              <div className="organisation-consultancy-details-grid">
                <article className="organisation-publication-choice-card organisation-publication-choice-card--consultancy">
                  <h2>What the consultancy can cover</h2>
                  <ul>
                    <li>Material inspection planning and coordination</li>
                    <li>Stage-wise inspection and progress review</li>
                    <li>Quality observations and inspection reporting</li>
                    <li>Handover and commissioning documentation support</li>
                  </ul>
                  <p>Final scope and charges are confirmed manually with the NLETA team.</p>
                </article>
                <div className="organisation-consultancy-contact">
                  <h3>Contact NLETA</h3>
                  <div>
                    <strong>Phone</strong>
                    <div className="organisation-contact-values">
                      {nletaContactDetails.phoneNumbers.map((phone) => (
                        <div className="organisation-contact-value-row" key={phone.href}>
                          <a href={phone.href}>{phone.display}</a>
                          <button type="button" onClick={() => copyContactValue(phone.display, 'Phone number')}>Copy</button>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div>
                    <strong>Email</strong>
                    <div className="organisation-contact-values">
                      {nletaContactDetails.emails.map((email) => (
                        <div className="organisation-contact-value-row" key={email.href}>
                          <a href={email.href}>{email.display}</a>
                          <button type="button" onClick={() => copyContactValue(email.display, 'Email address')}>Copy</button>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div><strong>Address</strong><span>{nletaContactDetails.address}</span></div>
                  <div>
                    <strong>Follow NLETA</strong>
                    <div className="organisation-contact-values">
                      {nletaContactDetails.socialLinks.map((social) => (
                        <a href={social.href} key={social.href} target="_blank" rel="noreferrer">{social.label}</a>
                      ))}
                    </div>
                  </div>
                  {contactCopyMessage && <span className="organisation-contact-copy-status" role="status">{contactCopyMessage}</span>}
                  <a className="organisation-primary-action" href={nletaContactDetails.phoneNumbers[0].href}>Call NLETA</a>
                </div>
              </div>
              <button
                type="button"
                className="organisation-secondary-action"
                onClick={() => setIsChoosingPublicationPath(false)}
                disabled={isPublishing}
              >
                Back to tender form
              </button>
            </div>
          ) : (
            <>
              <div className="organisation-publication-choice-heading">
                <button
                  type="button"
                  className="organisation-secondary-action"
                  onClick={() => setIsChoosingPublicationPath(false)}
                  disabled={isPublishing}
                >
                  Back to tender form
                </button>
                <span>Final step · choose a service path</span>
                <h1 id="publication-choice-title">How would you like to proceed?</h1>
                <p>Your tender details are ready. After submission, Admin will assign the Organisation publication fee and notify you to continue with payment.</p>
              </div>
              <div className="organisation-publication-choice-grid">
                <article className="organisation-publication-choice-card organisation-publication-choice-card--consultancy">
                  <span className="organisation-publication-choice-kicker">Assisted tender support</span>
                  <h2>Consultancy</h2>
                  <p>Material inspection, stage-wise progress review and handover support. Discuss the service scope and charges manually with NLETA.</p>
                  <ul>
                    <li>Inspection planning and coordination</li>
                    <li>Quality observations and reporting</li>
                    <li>Handover and commissioning documentation support</li>
                  </ul>
                  <button type="button" className="organisation-secondary-action" onClick={() => setIsConsultancyDetails(true)}>
                    Choose Consultancy
                  </button>
                </article>
                <article className="organisation-publication-choice-card organisation-publication-choice-card--independent">
                  <span className="organisation-publication-choice-kicker">Tender-specific payment</span>
                  <h2>Independent</h2>
                  <p>Submit this tender through the portal. Admin will set its individual fee; payment opens only after that fee is sent to your Organisation.</p>
                  <ul>
                    <li>Fee is set separately for this tender</li>
                    <li>Payment proof remains subject to Admin verification</li>
                    <li>Payment approval continues the existing publication workflow</li>
                  </ul>
                  <button
                    type="button"
                    className="organisation-primary-action"
                    onClick={publishTender}
                    disabled={isPublishing || !organisationDocumentsComplete}
                  >
                    {isPublishing ? 'Submitting tender…' : 'Independently'}
                  </button>
                </article>
              </div>
            </>
          )}
        </section>
      )}
    </div>
  );
}
