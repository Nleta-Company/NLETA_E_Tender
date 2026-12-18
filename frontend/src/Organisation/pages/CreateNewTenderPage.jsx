import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import { FiCheck, FiChevronDown, FiChevronRight, FiPlus, FiTrash2 } from 'react-icons/fi';
import { useNavigate } from 'react-router-dom';
import { organisationGet, organisationWrite } from '../../shared/auth/organisationApi';
import { useAuth } from '../../shared/auth/AuthContext';
import { nletaContactDetails } from '../../shared/config/contactDetails';
import MandatoryDocumentsModal from '../components/MandatoryDocumentsModal';

const steps = [
  'Tender & Organisation',
  'Equipment & Scope',
  'Specifications & Eligibility',
  'Documents & Commercial',
  'Dates & Terms',
];

const requiredFieldsByStep = [
  ['tender_title', 'work_category', 'tender_type', 'description', 'project_name', 'project_location', 'site_address', 'contact_person', 'contact_email', 'contact_number'],
  ['detailed_work_description'],
  ['technical_specifications', 'other_eligibility'],
  [],
  ['estimated_value', 'general_terms', 'terms_confirmation'],
];

const blankEquipment = {
  type: '',
  units: 1,
  make: '',
  model: '',
  capacity: '',
  floors: '',
  year: '',
  condition: '',
};

const tenderDraftStoragePrefix = 'nleta:organisation:tender-create-draft:v1:';
const equipmentTypes = ['Passenger Lift', 'Goods Lift', 'Escalator', 'Other'];
const equipmentConditionOptions = ['Existing', 'Operational', 'Under repair', 'Out of service'];
const departmentDivisionOptions = [
  'Maintenance Department',
  'Lift & Escalator Maintenance',
  'Projects Division',
  'Electrical Division',
  'Engineering Department',
  'Facility Management Department',
  'Engineering & Maintenance Division',
  'Electrical Department',
  'Operations & Facility Management',
  'Engineering & Maintenance',
  'Other',
];
const departmentDivisionLabels = {
  'Maintenance Department': 'RWA / Society — Maintenance Department',
  'Lift & Escalator Maintenance': 'Apartment Society — Lift & Escalator Maintenance',
  'Projects Division': 'Builder / Developer — Projects Division',
  'Electrical Division': 'Government Department — Electrical Division',
  'Engineering Department': 'Municipal Corporation — Engineering Department',
  'Facility Management Department': 'Hospital — Facility Management Department',
  'Engineering & Maintenance Division': 'Airport — Engineering & Maintenance Division',
  'Electrical Department': 'Railway — Electrical Department',
  'Operations & Facility Management': 'Mall — Operations & Facility Management',
  'Engineering & Maintenance': 'Hotel — Engineering & Maintenance',
};
const applicableStandardOptions = [
  'IS 14665 Series',
  'IS 15785',
  'National Building Code (NBC)',
  'Applicable State Lift Rules',
  'Other Applicable Standards',
  'Other',
];
const certificationOptions = [
  'ISO 9001',
  'ISO 14001',
  'ISO 45001',
  'Manufacturer Authorisation',
  'OEM Certification',
  'Safety Training Certification',
  'Technical Personnel Certification',
  'Other',
];
const paymentTermOptions = [
  '100% After Completion',
  '25% – 25% – 50% (Work Order – Material Delivery – Completion)',
  '30% – 60% – 10% (Advance – Work Progress – Commissioning)',
  '20% – 70% – 10% (Advance – Work Progress – Final Handover)',
  '10% – 40% – 40% – 10% (Advance – Material – Installation – Commissioning)',
  'Milestone Based',
  'Monthly Payment',
  'Quarterly Payment',
  'Half-Yearly Payment',
  'Annual Payment',
  'Custom Payment Terms',
];
const blankManpowerRow = { designation: '', qualification: '', experience: '', quantity: '' };
const blankPaymentStage = { description: '', value: '' };

function getStoredDraftField(fields, name) {
  const values = fields[name];
  return Array.isArray(values) ? String(values[0] || '') : '';
}

function collectTenderDraftFields(form) {
  const fields = {};
  for (const [name, value] of new FormData(form).entries()) {
    if (typeof value !== 'string') continue;
    if (!fields[name]) fields[name] = [];
    fields[name].push(value);
  }
  return fields;
}

function restoreTenderDraftFields(form, fields) {
  const controlledFields = new Set([
    'department_division_choice',
    'estimated_value',
    'emd_required',
    'emd_amount',
    'payment_terms_option',
  ]);

  Array.from(form.elements).forEach((field) => {
    if (!field.name || field.type === 'hidden' || controlledFields.has(field.name)) return;
    const values = Array.isArray(fields[field.name]) ? fields[field.name] : [];
    if (field.type === 'checkbox') {
      const shouldBeChecked = values.includes(field.value);
      if (field.checked !== shouldBeChecked) field.click();
      return;
    }
    if (field.type === 'radio') {
      const shouldBeChecked = values.includes(field.value);
      if (field.checked !== shouldBeChecked) field.click();
      return;
    }
    if (values.length) field.value = values[0];
  });
}

function normalizeDraftEquipment(rows) {
  if (!Array.isArray(rows) || !rows.length) return [{ ...blankEquipment }];
  return rows.map((row) => ({
    type: String(row?.type || ''),
    units: String(row?.units ?? blankEquipment.units),
    make: String(row?.make || ''),
    model: String(row?.model || ''),
    capacity: String(row?.capacity || ''),
    floors: String(row?.floors || ''),
    year: String(row?.year || ''),
    condition: String(row?.condition || ''),
  }));
}

function normalizeDraftManpower(rows) {
  if (!Array.isArray(rows)) return [];
  return rows.map((row) => ({
    designation: String(row?.designation || ''),
    qualification: String(row?.qualification || ''),
    experience: String(row?.experience || ''),
    quantity: String(row?.quantity || ''),
  }));
}

function normalizeDraftPaymentStages(stages) {
  if (!Array.isArray(stages) || !stages.length) return [{ ...blankPaymentStage }];
  return stages.map((stage) => ({
    description: String(stage?.description || ''),
    value: String(stage?.value || ''),
  }));
}

function ChoicePicker({
  id,
  label,
  name,
  className = 'organisation-field',
  options,
  optionLabels = {},
  value,
  placeholder,
  onChange,
  children,
}) {
  const controlId = id || name || label.toLowerCase().replace(/[^a-z0-9]+/g, '-');
  const labelId = `${controlId}-label`;
  const valueId = `${controlId}-value`;
  const listboxId = `${controlId}-options`;
  const triggerRef = useRef(null);
  const listboxRef = useRef(null);
  const [isOpen, setIsOpen] = useState(false);
  return (
    <div className={className}>
      <span id={labelId}>{label}</span>
      <div
        className="organisation-equipment-picker"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setIsOpen(false);
        }}
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            setIsOpen(false);
            triggerRef.current?.focus();
            return;
          }
          if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;

          event.preventDefault();
          const optionButtons = Array.from(event.currentTarget.querySelectorAll('[role="option"]'));
          if (!isOpen) {
            setIsOpen(true);
            window.requestAnimationFrame(() => listboxRef.current?.querySelector('[role="option"]')?.focus());
            return;
          }
          const currentIndex = optionButtons.indexOf(event.target);
          const direction = event.key === 'ArrowDown' ? 1 : -1;
          const nextIndex = currentIndex < 0
            ? (direction === 1 ? 0 : optionButtons.length - 1)
            : Math.min(Math.max(currentIndex + direction, 0), optionButtons.length - 1);
          optionButtons[nextIndex]?.focus();
        }}
      >
        <button
          ref={triggerRef}
          type="button"
          className="organisation-equipment-picker-trigger"
          aria-labelledby={`${labelId} ${valueId}`}
          aria-haspopup="listbox"
          aria-expanded={isOpen}
          aria-controls={listboxId}
          onClick={() => setIsOpen((open) => !open)}
        >
          <span id={valueId}>{value ? optionLabels[value] || value : placeholder}</span>
          <FiChevronDown aria-hidden="true" />
        </button>
        {isOpen && (
          <div className="organisation-equipment-picker-options" id={listboxId} ref={listboxRef} role="listbox" aria-labelledby={labelId}>
            {options.map((option) => (
              <button
                type="button"
                role="option"
                aria-selected={value === option}
                key={option}
                onClick={() => {
                  onChange(option);
                  setIsOpen(false);
                  triggerRef.current?.focus();
                }}
              >
                {optionLabels[option] || option}
              </button>
            ))}
          </div>
        )}
      </div>
      {name && <input type="hidden" name={name} value={value} />}
      {children}
    </div>
  );
}

function SelectWithOther({ label, name, options, optionLabels = {}, value, onChange }) {
  return (
    <ChoicePicker
      label={label}
      name={name}
      options={options}
      optionLabels={optionLabels}
      value={value}
      placeholder="Not specified"
      onChange={onChange}
    >
      {value === 'Other' && (
        <input name={`${name}_other`} required placeholder={`Specify ${label.toLowerCase()}`} />
      )}
    </ChoicePicker>
  );
}

function RequiredStandardsAndCertifications() {
  const [otherStandardSelected, setOtherStandardSelected] = useState(false);
  const [otherCertificationSelected, setOtherCertificationSelected] = useState(false);

  return (
    <fieldset className="organisation-requirement-field organisation-field--wide organisation-standards-certifications">
      <legend>Required Standards &amp; Certifications</legend>
      <div className="organisation-standards-certifications-groups">
        <section>
          <h3>Applicable standards <span>Optional</span></h3>
          <div className="organisation-checklist organisation-checklist--compact">
            {applicableStandardOptions.map((option) => (
              <label key={option}>
                <input
                  type="checkbox"
                  name="applicable_standard"
                  value={option}
                  onChange={(event) => {
                    if (option === 'Other') setOtherStandardSelected(event.target.checked);
                  }}
                />
                <span>{option}</span>
              </label>
            ))}
          </div>
          {otherStandardSelected && (
            <label className="organisation-field organisation-requirement-custom">
              <span>Specify other applicable standard</span>
              <input name="applicable_standard_other" placeholder="Enter the standard or rule (optional)" />
            </label>
          )}
          <label className="organisation-field organisation-requirement-custom">
            <span>Standard number, edition / year or additional details (optional)</span>
            <textarea name="applicable_standard_details" rows="2" placeholder="Add confirmed standard numbers or editions." />
          </label>
        </section>
        <section>
          <h3>Certifications <span>Optional</span></h3>
          <div className="organisation-certification-list">
            {certificationOptions.map((option) => (
              <div className="organisation-certification-row" key={option}>
                <label>
                  <input
                    type="checkbox"
                    name="certification_option"
                    value={option}
                    onChange={(event) => {
                      if (option === 'Other') setOtherCertificationSelected(event.target.checked);
                    }}
                  />
                  <span>{option}</span>
                </label>
              </div>
            ))}
          </div>
          {otherCertificationSelected && (
            <label className="organisation-field organisation-requirement-custom">
              <span>Other certification details (optional)</span>
              <input name="certification_other" placeholder="Enter a certification if needed" />
            </label>
          )}
        </section>
      </div>
    </fieldset>
  );
}

function getOtherSelection(data, name) {
  const selected = String(data.get(name) || '').trim();
  return selected === 'Other'
    ? String(data.get(`${name}_other`) || '').trim()
    : selected;
}

function getChecklistValues(data, name) {
  return data.getAll(name)
    .map((value) => value === 'Other'
      ? String(data.get(`${name}_other`) || '').trim() || 'Other'
      : String(value).trim())
    .filter(Boolean);
}

function joinRequirementLines(lines) {
  return lines.filter(Boolean).join('\n');
}

function getPercentageHundredths(value) {
  const match = String(value || '').trim().match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) return null;
  return Number(match[1]) * 100 + Number((match[2] || '').padEnd(2, '0'));
}

function getPaymentTermsError(selection, mode, stages) {
  if (!['Milestone Based', 'Custom Payment Terms'].includes(selection)) return '';
  if (!stages.length) return 'Add at least one payment stage.';
  if (stages.some((stage) => (
    !stage.description.trim()
    || !/^\d+(?:\.\d{1,2})?$/.test(stage.value.trim())
    || Number(stage.value) <= 0
  ))) {
    return 'Enter a description and a positive percentage or amount for every payment stage.';
  }
  if (mode === 'percentage') {
    const total = stages.reduce((sum, stage) => sum + (getPercentageHundredths(stage.value) || 0), 0);
    if (total !== 10000) return 'Percentage-based payment stages must total exactly 100%.';
  }
  return '';
}

function serializePaymentTerms(data, mode, stages) {
  const selection = String(data.get('payment_terms_option') || '').trim();
  if (!selection || !['Milestone Based', 'Custom Payment Terms'].includes(selection)) return selection;

  const stageLines = stages.map((stage, index) => (
    `Stage ${index + 1}: ${stage.description.trim()} | ${
      mode === 'percentage' ? `${stage.value.trim()}%` : `INR ${stage.value.trim()}`
    }`
  ));
  return [selection, `Basis: ${mode}`, ...stageLines].join('\n');
}

function getOrganisationFieldError(data) {
  return data.get('department_division_choice') === 'Other'
    && !String(data.get('department_division_choice_other') || '').trim()
    ? 'Specify the department or division selected as Other.'
    : '';
}

function getCommercialRequirementError(data, paymentTermsSelection, paymentValueMode, paymentStages) {
  if (data.get('emd_required') === 'yes') {
    const amount = String(data.get('emd_amount') || '').trim();
    if (!amount || !/^\d+(?:\.\d{1,2})?$/.test(amount) || Number(amount) <= 0) {
      return 'Enter the EMD amount when EMD is selected.';
    }
  }
  return getPaymentTermsError(paymentTermsSelection, paymentValueMode, paymentStages);
}

function EquipmentTypePicker({ index, value, onChange }) {
  return (
    <ChoicePicker
      id={`equipment-type-${index}`}
      label="Equipment type"
      options={equipmentTypes}
      value={value}
      placeholder="Select equipment"
      onChange={onChange}
    />
  );
}

function hasEquipmentDetails(item) {
  return Boolean(item.type || item.make.trim() || item.model.trim() || item.capacity.trim() || item.floors.trim() || item.year);
}

function getTenderScheduleError(data) {
  const dateRules = [
    {
      earlier: 'bid_submission_start',
      later: 'bid_submission_deadline',
      field: 'bid_submission_deadline',
      mustBeStrictlyAfter: true,
      message: 'Bid submission deadline must be after bid submission start.',
    },
    {
      earlier: 'bid_submission_deadline',
      later: 'technical_bid_opening',
      field: 'technical_bid_opening',
      mustBeStrictlyAfter: false,
      message: 'Technical bid opening cannot precede bid submission deadline.',
    },
    {
      earlier: 'technical_bid_opening',
      later: 'financial_bid_opening',
      field: 'financial_bid_opening',
      mustBeStrictlyAfter: false,
      message: 'Financial bid opening cannot precede technical bid opening.',
    },
  ];

  for (const rule of dateRules) {
    const earlier = data.get(rule.earlier);
    const later = data.get(rule.later);
    if (!earlier || !later) continue;

    const earlierTime = Date.parse(earlier);
    const laterTime = Date.parse(later);
    if (!Number.isFinite(earlierTime) || !Number.isFinite(laterTime)) continue;

    if (rule.mustBeStrictlyAfter ? laterTime <= earlierTime : laterTime < earlierTime) {
      return { field: rule.field, message: rule.message };
    }
  }

  return null;
}

function getTenderApiErrorMessage(error) {
  const responseData = error.response?.data;
  if (typeof responseData?.detail === 'string') return responseData.detail;
  if (!responseData || typeof responseData !== 'object') return '';

  return Object.entries(responseData)
    .flatMap(([field, value]) => {
      const fieldLabel = field.replace(/_/g, ' ');
      const messages = Array.isArray(value) ? value : [value];
      return messages
        .filter((message) => typeof message === 'string')
        .map((message) => `${fieldLabel}: ${message}`);
    })
    .join(' ');
}

export default function CreateNewTenderPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const formRef = useRef(null);
  const [step, setStep] = useState(0);
  const [visitedSteps, setVisitedSteps] = useState([0]);
  const [formRevision, setFormRevision] = useState(0);
  const [departmentDivisionChoice, setDepartmentDivisionChoice] = useState('');
  const [isDraftReady, setIsDraftReady] = useState(false);
  const [draftStatus, setDraftStatus] = useState('Loading saved draft…');
  const [equipment, setEquipment] = useState([blankEquipment]);
  const [manpowerRows, setManpowerRows] = useState([]);
  const [paymentStages, setPaymentStages] = useState([blankPaymentStage]);
  const [paymentTermsSelection, setPaymentTermsSelection] = useState('');
  const [paymentValueMode, setPaymentValueMode] = useState('percentage');
  const [emdRequired, setEmdRequired] = useState('');
  const [emdAmount, setEmdAmount] = useState('');
  const [preview, setPreview] = useState(false);
  const [saved, setSaved] = useState('');
  const [saveError, setSaveError] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);
  const [isChoosingPublicationPath, setIsChoosingPublicationPath] = useState(false);
  const [isConsultancyDetails, setIsConsultancyDetails] = useState(false);
  const [contactCopyMessage, setContactCopyMessage] = useState('');
  const [tenderId, setTenderId] = useState(null);
  const [organisationRequiredDocuments, setOrganisationRequiredDocuments] = useState([]);
  const [organisationDocumentsComplete, setOrganisationDocumentsComplete] = useState(false);
  const [organisationDocumentCheckError, setOrganisationDocumentCheckError] = useState('');
  const [isCheckingOrganisationDocuments, setIsCheckingOrganisationDocuments] = useState(false);
  const [showDocumentModal, setShowDocumentModal] = useState(false);
  const [estimatedValue, setEstimatedValue] = useState('');
  const draftKey = user?.id ? `${tenderDraftStoragePrefix}${user.id}` : '';

  const loadOrganisationDocumentStatus = useCallback(async (isRequestActive = () => true) => {
    if (isRequestActive()) setIsCheckingOrganisationDocuments(true);
    try {
      const profile = await organisationGet('/organisation/profile/');
      if (!isRequestActive()) return false;

      setOrganisationRequiredDocuments(profile.required_documents || []);
      setOrganisationDocumentsComplete(Boolean(profile.documents_complete));
      [
        ['contact_person', profile.authorised_representative],
        ['contact_email', profile.official_email],
        ['contact_number', profile.mobile_number],
      ].forEach(([name, value]) => {
        const field = formRef.current?.elements.namedItem(name);
        if (field && !field.value && value) field.value = value;
      });
      setFormRevision((revision) => revision + 1);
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
    if (!draftKey) return undefined;

    let active = true;
    let firstFrame = 0;
    let secondFrame = 0;
    try {
      const serializedDraft = window.localStorage.getItem(draftKey);
      if (!serializedDraft) {
        setDraftStatus('Draft auto-saves in this browser.');
        setIsDraftReady(true);
        return undefined;
      }

      const draft = JSON.parse(serializedDraft);
      if (draft?.version !== 1 || !draft.fields || typeof draft.fields !== 'object') {
        throw new Error('The saved draft format is not supported.');
      }

      const fields = draft.fields;
      setDraftStatus('Restoring saved draft…');
      setDepartmentDivisionChoice(getStoredDraftField(fields, 'department_division_choice'));
      setEstimatedValue(getStoredDraftField(fields, 'estimated_value'));
      setEmdRequired(getStoredDraftField(fields, 'emd_required'));
      setEmdAmount(getStoredDraftField(fields, 'emd_amount'));
      setPaymentTermsSelection(getStoredDraftField(fields, 'payment_terms_option'));
      setPaymentValueMode(draft.paymentValueMode === 'amount' ? 'amount' : 'percentage');
      setEquipment(normalizeDraftEquipment(draft.equipment));
      setManpowerRows(normalizeDraftManpower(draft.manpowerRows));
      setPaymentStages(normalizeDraftPaymentStages(draft.paymentStages));
      const restoredStep = Number.isInteger(draft.step) && draft.step >= 0 && draft.step < steps.length
        ? draft.step
        : 0;
      setStep(restoredStep);
      setVisitedSteps(
        Array.isArray(draft.visitedSteps)
          ? [...new Set(draft.visitedSteps.filter((index) => Number.isInteger(index) && index >= 0 && index < steps.length))]
          : [0],
      );

      firstFrame = window.requestAnimationFrame(() => {
        if (!active) return;
        if (formRef.current) restoreTenderDraftFields(formRef.current, fields);
        secondFrame = window.requestAnimationFrame(() => {
          if (!active) return;
          if (formRef.current) restoreTenderDraftFields(formRef.current, fields);
          setDraftStatus('Saved draft restored. Changes auto-save in this browser.');
          setIsDraftReady(true);
        });
      });
    } catch (error) {
      setDraftStatus(`Could not restore saved draft: ${error.message}`);
    }

    return () => {
      active = false;
      window.cancelAnimationFrame(firstFrame);
      window.cancelAnimationFrame(secondFrame);
    };
  }, [draftKey]);

  const persistTenderDraft = useCallback(() => {
    if (!draftKey || !formRef.current) {
      setDraftStatus('Could not save draft because the organisation session is unavailable.');
      return;
    }

    try {
      window.localStorage.setItem(draftKey, JSON.stringify({
        version: 1,
        savedAt: new Date().toISOString(),
        fields: collectTenderDraftFields(formRef.current),
        departmentDivisionChoice,
        equipment,
        manpowerRows,
        paymentStages,
        paymentValueMode,
        step,
        visitedSteps,
      }));
      setDraftStatus('Draft saved in this browser.');
    } catch (error) {
      setDraftStatus(`Could not auto-save draft: ${error.message}`);
    }
  }, [
    departmentDivisionChoice,
    draftKey,
    emdAmount,
    emdRequired,
    estimatedValue,
    equipment,
    manpowerRows,
    paymentStages,
    paymentTermsSelection,
    paymentValueMode,
    step,
    visitedSteps,
  ]);

  useEffect(() => {
    if (!isDraftReady || !draftKey) return undefined;
    persistTenderDraft();
    return undefined;
  }, [draftKey, formRevision, isDraftReady, persistTenderDraft]);

  useEffect(() => {
    let active = true;
    let retryTimer;
    const verifyDocuments = async () => {
      const loaded = await loadOrganisationDocumentStatus(() => active);
      if (!loaded && active) {
        retryTimer = window.setTimeout(
          () => loadOrganisationDocumentStatus(() => active),
          1000,
        );
      }
    };
    verifyDocuments();
    return () => {
      active = false;
      window.clearTimeout(retryTimer);
    };
  }, [loadOrganisationDocumentStatus]);

  function isStepComplete(index) {
    if (index === 0 && formRef.current && getOrganisationFieldError(new FormData(formRef.current))) return false;
    if (index === 1 && equipment.some((item) => hasEquipmentDetails(item) && !item.type)) return false;
    if (index === 3 && (
      !organisationDocumentsComplete ||
      !formRef.current?.querySelector('input[name="required_documents"]:checked')
    )) return false;
    if (index === 3 && formRef.current) {
      const data = new FormData(formRef.current);
      if (getCommercialRequirementError(data, paymentTermsSelection, paymentValueMode, paymentStages)) return false;
    }
    const form = formRef.current;
    if (!form) return false;
    return requiredFieldsByStep[index].every((name) => {
      const field = form.elements.namedItem(name);
      if (!field || typeof field.checkValidity !== 'function' || !field.checkValidity()) return false;
      return field.type === 'checkbox' || field.tagName === 'SELECT'
        ? field.checked !== false && Boolean(field.value)
        : Boolean(field.value.trim());
    });
  }

  function visitStep(nextStep) {
    setStep(nextStep);
    setVisitedSteps((visited) => visited.includes(nextStep) ? visited : [...visited, nextStep]);
  }

  function updateManpowerRow(index, field, value) {
    setManpowerRows((rows) => rows.map((row, rowIndex) => (
      rowIndex === index ? { ...row, [field]: value } : row
    )));
  }

  function updatePaymentStage(index, field, value) {
    setPaymentStages((stages) => stages.map((stage, stageIndex) => (
      stageIndex === index ? { ...stage, [field]: value } : stage
    )));
  }

  function validateConditionalFields(currentStep) {
    const form = formRef.current;
    if (!form) return true;
    const data = new FormData(form);
    const validationError = currentStep === 0
      ? getOrganisationFieldError(data)
      : currentStep === 3
        ? getCommercialRequirementError(data, paymentTermsSelection, paymentValueMode, paymentStages)
        : '';
    if (!validationError) return true;

    setSaved(validationError);
    setSaveError(true);
    return false;
  }

  function goNext(event) {
    event.preventDefault();
    if (!validateConditionalFields(step)) return;
    setSaved('');
    setSaveError(false);
    if (step < steps.length - 1) visitStep(step + 1);
  }

  function validateTenderForSubmission() {
    if (!organisationDocumentsComplete) {
      setStep(3);
      setVisitedSteps((visited) => visited.includes(3) ? visited : [...visited, 3]);
      setShowDocumentModal(true);
      return false;
    }

    const data = new FormData(formRef.current);
    const organisationError = getOrganisationFieldError(data);
    if (organisationError) {
      visitStep(0);
      setSaved(organisationError);
      setSaveError(true);
      return false;
    }
    const commercialError = getCommercialRequirementError(
      data,
      paymentTermsSelection,
      paymentValueMode,
      paymentStages,
    );
    if (commercialError) {
      visitStep(3);
      setSaved(commercialError);
      setSaveError(true);
      return false;
    }

    const incompleteStep = steps.findIndex((_, index) => !isStepComplete(index));
    if (incompleteStep !== -1) {
      visitStep(incompleteStep);
      setSaved(`Complete the required fields in ${steps[incompleteStep]} before publishing.`);
      setSaveError(true);
      const firstMissing = requiredFieldsByStep[incompleteStep].find((name) => {
        const field = formRef.current?.elements.namedItem(name);
        return !field || !field.checkValidity();
      });
      if (firstMissing) {
        window.requestAnimationFrame(() => formRef.current?.elements.namedItem(firstMissing)?.focus());
      }
      return false;
    }

    const scheduleError = getTenderScheduleError(data);
    if (scheduleError) {
      setSaved(scheduleError.message);
      setSaveError(true);
      window.requestAnimationFrame(() => formRef.current?.elements.namedItem(scheduleError.field)?.focus());
      return false;
    }
    return true;
  }

  function showPublicationOptions() {
    if (!validateTenderForSubmission()) return;
    setSaved('');
    setSaveError(false);
    setIsConsultancyDetails(false);
    setIsChoosingPublicationPath(true);
  }

  async function copyContactValue(value, label) {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error('Clipboard access is unavailable.');
      }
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

    const data = new FormData(formRef.current);

    const technicalSpecifications = String(data.get('technical_specifications') || '').trim();
    const applicableStandards = getChecklistValues(data, 'applicable_standard');
    const certificationLines = data.getAll('certification_option').map((option) => {
      const label = option === 'Other'
        ? String(data.get('certification_other') || '').trim() || 'Other'
        : option;
      return label;
    });
    const manpowerLines = manpowerRows
      .filter((row) => Object.values(row).some((value) => String(value).trim()))
      .map((row, index) => {
        const details = [
          row.designation.trim(),
          row.qualification.trim() ? `Qualification: ${row.qualification.trim()}` : '',
          row.experience ? `Minimum experience: ${row.experience} years` : '',
          row.quantity ? `Required quantity: ${row.quantity}` : '',
        ].filter(Boolean);
        return details.length ? `${index + 1}. ${details.join(' | ')}` : '';
      });
    const minimumExperienceLines = [
      data.get('experience_years') ? `Minimum years: ${data.get('experience_years')}` : '',
      data.get('completed_projects') ? `Completed projects: ${data.get('completed_projects')}` : '',
      data.get('minimum_project_value')
        ? `Minimum project value: ₹${data.get('minimum_project_value')}`
        : '',
    ];
    const financialEligibilityLines = [
      data.get('minimum_financial_turnover')
        ? `Minimum financial turnover: ₹${data.get('minimum_financial_turnover')}`
        : '',
      data.get('financial_eligibility_details')
        ? String(data.get('financial_eligibility_details')).trim()
        : '',
    ];
    const paymentTerms = serializePaymentTerms(data, paymentValueMode, paymentStages);
    const payload = {
      tender_title: data.get('tender_title') || '',
      work_category: data.get('work_category') || '',
      tender_type: data.get('tender_type') || '',
      description: data.get('description') || '',
      project_name: data.get('project_name') || '',
      project_location: data.get('project_location') || '',
      site_address: data.get('site_address') || '',
      department_division: getOtherSelection(data, 'department_division_choice'),
      contact_person: data.get('contact_person') || '',
      contact_email: data.get('contact_email') || '',
      contact_number: data.get('contact_number') || '',
      terms_confirmed: data.get('terms_confirmation') === 'on',
      scope_category: data.get('scope_category') || '',
      detailed_work_description: data.get('detailed_work_description') || '',
      breakdown_response_requirements: data.get('breakdown_response_requirements') || '',
      technical_specifications: technicalSpecifications,
      safety_requirements: String(data.get('safety_requirements') || '').trim(),
      inspection_requirements: joinRequirementLines([
        applicableStandards.length ? `Applicable standards: ${applicableStandards.join(', ')}` : '',
        data.get('applicable_standard_details')
          ? `Standard number, edition/year or details: ${String(data.get('applicable_standard_details')).trim()}`
          : '',
      ]),
      minimum_experience: joinRequirementLines(minimumExperienceLines),
      technical_manpower: manpowerLines.join('\n'),
      other_eligibility: String(data.get('other_eligibility') || '').trim(),
      required_licences: String(data.get('required_licences') || '').trim(),
      required_certifications: certificationLines.join('\n'),
      financial_eligibility: joinRequirementLines(financialEligibilityLines),
      required_documents: data.getAll('required_documents'),
      estimated_value: data.get('estimated_value') || null,
      emd_amount: data.get('emd_required') === 'yes' ? data.get('emd_amount') || null : null,
      contract_duration: data.get('contract_duration') || '',
      payment_terms: paymentTerms,
      commercial_conditions: data.get('commercial_conditions') || '',
      publication_date: data.get('publication_date') || null,
      document_download_start: data.get('document_download_start') || null,
      document_download_end: data.get('document_download_end') || null,
      pre_bid_meeting: data.get('pre_bid_meeting') || null,
      clarification_deadline: data.get('clarification_deadline') || null,
      bid_submission_start: data.get('bid_submission_start') || null,
      bid_submission_deadline: data.get('bid_submission_deadline') || null,
      technical_bid_opening: data.get('technical_bid_opening') || null,
      financial_bid_opening: data.get('financial_bid_opening') || null,
      general_terms: data.get('general_terms') || '',
      special_conditions: data.get('special_conditions') || '',
      contract_conditions: data.get('contract_conditions') || '',
      equipment: equipment.filter(hasEquipmentDetails).map((item) => ({
        equipment_type: item.type,
        quantity: Number(item.units) || 1,
        manufacturer: item.make,
        model: item.model,
        rated_capacity: item.capacity,
        floors_stops: item.floors,
        installation_year: item.year ? Number(item.year) : null,
        existing_condition: item.condition,
      })),
    };
    setIsPublishing(true);
    try {
        const created = tenderId
          ? await organisationWrite('patch', `/organisation/tenders/${tenderId}/`, payload)
          : await organisationWrite('post', '/organisation/tenders/', payload);
        setTenderId(created.id);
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
      setSaved(getTenderApiErrorMessage(error) || 'Could not publish the tender or continue to payment.');
      setSaveError(true);
    } finally {
      setIsPublishing(false);
    }
  }

  function updateEquipment(index, field, value) {
    setEquipment((items) => items.map((item, itemIndex) => itemIndex === index ? { ...item, [field]: value } : item));
  }

  function goNext(event) {
    event.preventDefault();
    if (step < steps.length - 1) visitStep(step + 1);
  }

  return (
    <div className="organisation-page">
      <div className="organisation-create-form-view" hidden={isChoosingPublicationPath}>
      <div className="organisation-page-heading organisation-page-heading--form">
        <div>
          <nav className="organisation-breadcrumb" aria-label="Breadcrumb"><span>Tender Management</span><b>/</b><strong>Create New Tender</strong></nav>
          <h1>Create New Tender</h1>
          <p>Complete the required tender details, then choose Consultancy or Independent before continuing.</p>
          <p className="organisation-form-hint" role="status">{draftStatus}</p>
        </div>
      </div>

      {saved && <div className={`organisation-save-note${saveError ? ' organisation-save-note--error' : ''}`} role={saveError ? 'alert' : 'status'}>{saved}</div>}
      {organisationDocumentCheckError && (
        <div className="organisation-save-note organisation-save-note--error" role="alert">
          <span>{organisationDocumentCheckError}</span>
          <button
            type="button"
            className="organisation-secondary-action"
            onClick={() => loadOrganisationDocumentStatus()}
            disabled={isCheckingOrganisationDocuments}
          >
            {isCheckingOrganisationDocuments ? 'Checking…' : 'Retry document check'}
          </button>
        </div>
      )}

      <div className="organisation-stepper" aria-label="Tender form progress">
        {steps.map((label, index) => {
          const complete = isStepComplete(index);
          const incomplete = visitedSteps.includes(index) && !complete;
          return (
            <Fragment key={label}>
              <button
                type="button"
                className={`${index === step ? 'active' : ''} ${complete ? 'complete' : ''} ${incomplete ? 'incomplete' : ''}`}
                onClick={() => visitStep(index)}
              >
                <span>{complete && <FiCheck />}</span>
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
        onInput={() => setFormRevision((revision) => revision + 1)}
        onChange={() => setFormRevision((revision) => revision + 1)}
      >
        <section className="organisation-form-section">
          <div className="organisation-form-section-heading">
            <h2>{steps[step]}</h2>
          </div>

          <div className="organisation-form-step" hidden={step !== 0}>
            <div className="organisation-form-grid">
              <label className="organisation-field organisation-field--wide"><span>Tender title <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input name="tender_title" required placeholder="Enter tender title" /></label>
              <label className="organisation-field"><span>Tender category <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><select name="work_category" required defaultValue=""><option value="" disabled>Select category</option><option>Lift Annual Maintenance</option><option>Escalator Maintenance</option><option>Lift Installation</option><option>Lift Modernisation</option><option>Safety Inspection / Audit</option></select><small>What service or equipment is being procured.</small></label>
              <label className="organisation-field"><span>Tender type <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><select name="tender_type" required defaultValue=""><option value="" disabled>Select tender type</option><option>Open Tender</option><option>RWA Tender</option><option>Government Tender</option></select></label>
              <label className="organisation-field organisation-field--wide"><span>Tender summary <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><textarea name="description" required rows="3" placeholder="Briefly explain why this procurement is needed." /><small>Detailed tasks and deliverables are entered in the Equipment & Scope section.</small></label>
              <label className="organisation-field"><span>Project name <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input name="project_name" required /></label>
              <label className="organisation-field"><span>Project location <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input name="project_location" required placeholder="City / district" /></label>
              <label className="organisation-field organisation-field--wide"><span>Site address <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><textarea name="site_address" required rows="3" placeholder="Enter full site address including postal code" /></label>
              <SelectWithOther
                label="Department / division"
                name="department_division_choice"
                options={departmentDivisionOptions}
                optionLabels={departmentDivisionLabels}
                value={departmentDivisionChoice}
                onChange={setDepartmentDivisionChoice}
              />
              <p className="organisation-form-hint">Tender contact details are prefilled from your organisation profile; edit them if this tender has a different contact.</p>
              <label className="organisation-field"><span>Tender contact person <span className="organisation-required-asterisk" aria-hidden="true" placeholder="Enter contact person's name">*</span></span><input name="contact_person" required /></label>
              <label className="organisation-field"><span>Tender contact email <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input name="contact_email" required type="email" /></label>
              <label className="organisation-field"><span>Tender contact number <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><input name="contact_number" required type="tel" /></label>
            </div>
          </div>

          <div className="organisation-form-step" hidden={step !== 1}>
            <div className="organisation-equipment">
              {equipment.map((item, index) => (
                <fieldset className="organisation-equipment-card" key={index}>
                  <legend>Equipment {index + 1}</legend>
                  <div className="organisation-form-grid">
                    <EquipmentTypePicker
                      index={index}
                      value={item.type}
                      onChange={(value) => updateEquipment(index, 'type', value)}
                    />
                    <label className="organisation-field"><span>Quantity of items</span><input type="number" min="1" value={item.units} onChange={(event) => updateEquipment(index, 'units', event.target.value)} /></label>
                    <label className="organisation-field"><span>Manufacturer / make</span><input value={item.make} onChange={(event) => updateEquipment(index, 'make', event.target.value)} /></label>
                    <label className="organisation-field"><span>Model</span><input value={item.model} onChange={(event) => updateEquipment(index, 'model', event.target.value)} /></label>
                    <label className="organisation-field"><span>Rated Load capacity</span><input value={item.capacity} onChange={(event) => updateEquipment(index, 'capacity', event.target.value)} placeholder="e.g. 6 persons / 408 kg" /></label>
                    <label className="organisation-field"><span>Number of Floors / stops</span><input value={item.floors} onChange={(event) => updateEquipment(index, 'floors', event.target.value)} /></label>
                    <label className="organisation-field"><span>Installation year</span><input type="number" min="1950" value={item.year} onChange={(event) => updateEquipment(index, 'year', event.target.value)} /></label>
                    <ChoicePicker
                      id={`equipment-condition-${index}`}
                      label="Current condition"
                      options={equipmentConditionOptions}
                      value={item.condition}
                      placeholder="Select condition"
                      onChange={(value) => updateEquipment(index, 'condition', value)}
                    />
                  </div>
                  {equipment.length > 1 && (
                    <button type="button" className="organisation-remove-button" onClick={() => setEquipment((items) => items.filter((_, itemIndex) => itemIndex !== index))}>
                      <FiTrash2 /> Remove equipment
                    </button>
                  )}
                </fieldset>
              ))}
              <button type="button" className="organisation-secondary-action" onClick={() => setEquipment((items) => [...items, { ...blankEquipment }])}>
                <FiPlus /> Add Equipment
              </button>
            </div>
            <div className="organisation-form-grid">
              <label className="organisation-field organisation-field--wide"><span>Service / contract model</span><select name="scope_category" defaultValue=""><option value="">Select if applicable</option><option>Annual Maintenance Contract (AMC)</option><option>Comprehensive Maintenance</option><option>Lift Installation</option><option>Modernisation</option><option>Safety Inspection / Audit</option><option>Repair and Replacement</option></select><small>This describes the delivery model; Tender category identifies the service area.</small></label>
              <label className="organisation-field organisation-field--wide"><span>Detailed scope of work <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><textarea name="detailed_work_description" required rows="5" placeholder="List the tasks, quantities, deliverables and response expectations." /></label>
              <label className="organisation-field organisation-field--wide"><span>Breakdown response requirements</span><textarea name="breakdown_response_requirements" rows="3" placeholder="Specify response time, escalation and emergency support requirements." /></label>
            </div>
          </div>

          <div className="organisation-form-step" hidden={step !== 2}>
            <div className="organisation-form-grid">
              <label className="organisation-field organisation-field--wide"><span>Technical specifications <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><textarea name="technical_specifications" required rows="5" placeholder="Enter the specifications applicable to this procurement." /></label>
              <p className="organisation-form-hint">Quantity, capacity and floors / stops remain in Equipment &amp; Scope.</p>
              <label className="organisation-field organisation-field--wide"><span>Safety and inspection requirements</span><textarea name="safety_requirements" rows="4" placeholder="Enter the safety and inspection requirements for this tender." /></label>

              <label className="organisation-field"><span>Minimum relevant experience (years)</span><input name="experience_years" type="number" min="0" step="1" /></label>
              <label className="organisation-field"><span>Completed similar projects</span><input name="completed_projects" type="number" min="0" step="1" /></label>
              <label className="organisation-field"><span>Minimum project value (₹)</span><input name="minimum_project_value" type="number" min="0" step="0.01" /></label>

              <fieldset className="organisation-requirement-field organisation-field--wide">
                <legend>Technical manpower requirement (optional)</legend>
                <div className="organisation-manpower-list">
                  {manpowerRows.map((row, index) => (
                    <div className="organisation-manpower-row" key={index}>
                      <label className="organisation-field">
                        <span>Designation / Role</span>
                        <input
                          list="technical-manpower-roles"
                          value={row.designation}
                          onChange={(event) => updateManpowerRow(index, 'designation', event.target.value)}
                          placeholder="Choose or enter a role"
                        />
                      </label>
                      <label className="organisation-field">
                        <span>Qualification</span>
                        <input value={row.qualification} onChange={(event) => updateManpowerRow(index, 'qualification', event.target.value)} />
                      </label>
                      <label className="organisation-field">
                        <span>Minimum experience (years)</span>
                        <input type="number" min="0" step="0.1" value={row.experience} onChange={(event) => updateManpowerRow(index, 'experience', event.target.value)} />
                      </label>
                      <label className="organisation-field">
                        <span>Required quantity</span>
                        <input type="number" min="1" step="1" value={row.quantity} onChange={(event) => updateManpowerRow(index, 'quantity', event.target.value)} />
                      </label>
                      <button
                        type="button"
                        className="organisation-remove-button"
                        aria-label={`Remove manpower row ${index + 1}`}
                        onClick={() => setManpowerRows((rows) => rows.filter((_, rowIndex) => rowIndex !== index))}
                      >
                        <FiTrash2 aria-hidden="true" /> Remove
                      </button>
                    </div>
                  ))}
                </div>
                <datalist id="technical-manpower-roles">
                  {['Lift Engineer', 'Supervisor', 'Lift Technician', 'Safety Officer', 'Other'].map((role) => <option value={role} key={role} />)}
                </datalist>
                <button type="button" className="organisation-secondary-action" onClick={() => setManpowerRows((rows) => [...rows, { ...blankManpowerRow }])}>
                  <FiPlus aria-hidden="true" /> Add Manpower
                </button>
              </fieldset>

              <label className="organisation-field"><span>Minimum average annual turnover Last 3 year (₹)</span><input name="minimum_financial_turnover" type="number" min="0" step="0.01" /></label>
              <label className="organisation-field"><span>Financial eligibility details</span><textarea name="financial_eligibility_details" rows="3" placeholder="Add the existing turnover / financial eligibility conditions." /></label>
              <label className="organisation-field organisation-field--wide"><span>Eligibility criteria and additional details <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><textarea name="other_eligibility" required rows="4" placeholder="Enter the tender's additional eligibility requirements." /></label>

              <label className="organisation-field organisation-field--wide"><span>Required licences</span><textarea name="required_licences" rows="3" placeholder="Enter any required statutory or contractor licences." /></label>
              <RequiredStandardsAndCertifications />
            </div>
          </div>

          <div className="organisation-form-step" hidden={step !== 3}>
            <div className="organisation-required-docs-note">
              Your organisation profile documents must be submitted before publishing. <button type="button" onClick={() => setShowDocumentModal(true)}>View profile requirements</button>
            </div>
            <p className="organisation-checklist-note">Select the documents bidders must submit with their bids. Nothing is preselected; choose at least one.</p>
            <div className="organisation-checklist">
              {['Company registration', 'PAN', 'GST registration', 'Experience certificates','Udyam (MSME)', 'Catalog', 'Work orders', 'Completion certificates', 'Technical compliance', 'Licences and certifications', 'Financial documents', 'Other supporting documents'].map((document) => (
                <label key={document}><input type="checkbox" name="required_documents" value={document} /><span>{document}</span></label>
              ))}
            </div>
            <div className="organisation-form-grid">
              <label className="organisation-field organisation-field--wide">
                <span>Estimated tender value (₹) <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                <input
                  name="estimated_value"
                  type="number"
                  min="1"
                  step="0.01"
                  value={estimatedValue}
                  onChange={(event) => setEstimatedValue(event.target.value)}
                  required
                />
                <small>Enter the estimated project value for tender details. Admin will assign the Organisation publication fee after submission.</small>
              </label>
              <div className="organisation-field organisation-field--wide">
                <div className="organisation-emd-fields">
                  <div className="organisation-field">
                    <span id="emd-required-label">EMD required? <small>Optional</small></span>
                    <input type="hidden" name="emd_required" value={emdRequired} />
                    <div className="organisation-emd-choice" role="group" aria-labelledby="emd-required-label">
                      <button
                        type="button"
                        className={emdRequired === 'yes' ? 'is-selected' : ''}
                        aria-pressed={emdRequired === 'yes'}
                        onClick={() => setEmdRequired('yes')}
                      >
                        Yes
                      </button>
                      <button
                        type="button"
                        className={emdRequired === 'no' ? 'is-selected' : ''}
                        aria-pressed={emdRequired === 'no'}
                        onClick={() => setEmdRequired('no')}
                      >
                        No
                      </button>
                    </div>
                    <small>Choose Yes to enter an EMD amount. Leave both unselected if not applicable.</small>
                  </div>
                  {emdRequired === 'yes' && (
                    <label className="organisation-field organisation-emd-amount-card">
                      <span>Enter EMD amount (₹) <span className="organisation-required-asterisk" aria-hidden="true">*</span></span>
                      <input
                        name="emd_amount"
                        type="number"
                        min="0.01"
                        step="0.01"
                        value={emdAmount}
                        onChange={(event) => setEmdAmount(event.target.value)}
                        required
                      />
                      <small>Required because EMD is enabled.</small>
                    </label>
                  )}
                </div>
              </div>
              <label className="organisation-field"><span>Contract duration</span><input name="contract_duration" placeholder="e.g. 24 months" /></label>
              <ChoicePicker
                className="organisation-field organisation-field--wide"
                label="Payment terms"
                name="payment_terms_option"
                options={paymentTermOptions}
                value={paymentTermsSelection}
                placeholder="Select if applicable"
                onChange={setPaymentTermsSelection}
              >
                <small>Custom and milestone schedules support percentage splits or fixed rupee amounts.</small>
              </ChoicePicker>
              {['Milestone Based', 'Custom Payment Terms'].includes(paymentTermsSelection) && (
                <div className="organisation-payment-schedule organisation-field--wide">
                  <label className="organisation-field">
                    <span>Stage value type</span>
                    <select value={paymentValueMode} onChange={(event) => setPaymentValueMode(event.target.value)}>
                      <option value="percentage">Percentage of contract value</option>
                      <option value="amount">Fixed amount (₹)</option>
                    </select>
                  </label>
                  {paymentValueMode === 'percentage' && (
                    <p className="organisation-payment-schedule-total">
                      Percentage total: {(paymentStages.reduce((sum, stage) => sum + (getPercentageHundredths(stage.value) || 0), 0) / 100).toFixed(2)}% (must equal 100%)
                    </p>
                  )}
                  {paymentStages.map((stage, index) => (
                    <div className="organisation-payment-stage" key={index}>
                      <label className="organisation-field">
                        <span>Stage {index + 1} description</span>
                        <input
                          value={stage.description}
                          onChange={(event) => updatePaymentStage(index, 'description', event.target.value)}
                          required
                          placeholder="e.g. Material delivery"
                        />
                      </label>
                      <label className="organisation-field">
                        <span>{paymentValueMode === 'percentage' ? 'Percentage' : 'Amount (₹)'}</span>
                        <input
                          type="number"
                          min="0.01"
                          max={paymentValueMode === 'percentage' ? '100' : undefined}
                          step="0.01"
                          value={stage.value}
                          onChange={(event) => updatePaymentStage(index, 'value', event.target.value)}
                          required
                        />
                      </label>
                      <button
                        type="button"
                        className="organisation-remove-button"
                        aria-label={`Remove payment stage ${index + 1}`}
                        onClick={() => setPaymentStages((stages) => stages.filter((_, stageIndex) => stageIndex !== index))}
                      >
                        <FiTrash2 aria-hidden="true" /> Remove stage
                      </button>
                    </div>
                  ))}
                  <button type="button" className="organisation-secondary-action" onClick={() => setPaymentStages((stages) => [...stages, { ...blankPaymentStage }])}>
                    <FiPlus aria-hidden="true" /> Add payment stage
                  </button>
                </div>
              )}
              <label className="organisation-field organisation-field--wide"><span>Other commercial conditions</span><textarea name="commercial_conditions" rows="4" /></label>
            </div>
          </div>

          <div className="organisation-form-step" hidden={step !== 4}>
            <div className="organisation-form-grid">
              {[
                { label: 'Tender publication date', name: 'publication_date' },
                { label: 'Document download start date', name: 'document_download_start' },
                { label: 'Document download end date', name: 'document_download_end' },
                { label: 'Pre-bid meeting', name: 'pre_bid_meeting' },
                { label: 'Clarification deadline', name: 'clarification_deadline' },
                { label: 'Bid submission start', name: 'bid_submission_start' },
                { label: 'Bid submission deadline', name: 'bid_submission_deadline' },
                { label: 'Technical bid opening', name: 'technical_bid_opening' },
                { label: 'Financial bid opening', name: 'financial_bid_opening' },
              ].map(({ label, name }) => (
                <label className="organisation-field" key={label}>
                  <span>{label}</span>
                  <input name={name} type="datetime-local" />
                </label>
              ))}
              <label className="organisation-field organisation-field--wide"><span>General terms and conditions <span className="organisation-required-asterisk" aria-hidden="true">*</span></span><textarea name="general_terms" required rows="5" /></label>
              <label className="organisation-field organisation-field--wide"><span>Special conditions</span><textarea name="special_conditions" rows="3" /></label>
              <label className="organisation-field organisation-field--wide"><span>Contract conditions</span><textarea name="contract_conditions" rows="3" /></label>
              <label className="organisation-check-confirm organisation-field--wide"><input type="checkbox" name="terms_confirmation" required /><span>I confirm that this tender has been reviewed by the authorised organisation representative. <span className="organisation-required-asterisk" aria-hidden="true">*</span></span></label>
            </div>
          </div>
        </section>

        <div className="organisation-form-actions">
          <button type="button" className="organisation-secondary-action" disabled={step === 0} onClick={() => visitStep(step - 1)}>Previous</button>
          <button type="button" className="organisation-secondary-action" disabled={!isDraftReady || !draftKey} onClick={persistTenderDraft}>Save draft</button>
          <button type="button" className="organisation-secondary-action" onClick={() => setPreview(true)}>Preview</button>
          {step < steps.length - 1 ? (
            <button type="button" className="organisation-primary-action" onClick={goNext}>Next</button>
          ) : (
            <button
              type="button"
              className="organisation-primary-action"
              disabled={isPublishing || !organisationDocumentsComplete}
              onClick={showPublicationOptions}
            >
              Publish
            </button>
          )}
        </div>
      </form>

      {preview && (
        <div className="organisation-dialog-backdrop" role="presentation">
          <section className="organisation-dialog" role="dialog" aria-modal="true" aria-labelledby="tender-preview-title">
            <button type="button" className="organisation-dialog-close" onClick={() => setPreview(false)} aria-label="Close preview"><FiCheck /></button>
            <span className="organisation-dialog-tag">Tender Preview</span>
            <h2 id="tender-preview-title">Tender Preview</h2>
            <p>This preview is based on the current form state. It is not submitted or published.</p>
            <div className="organisation-preview-grid">
              <div><span>Organisation</span><strong>From saved organisation profile</strong></div>
              <div><span>Category</span><strong>{formRef.current?.elements.namedItem('work_category')?.value || 'Not selected'}</strong></div>
              <div><span>Submission deadline</span><strong>{formRef.current?.elements.namedItem('bid_submission_deadline')?.value || 'Not configured'}</strong></div>
            </div>
            <button type="button" className="organisation-primary-action" onClick={() => setPreview(false)}>Close Preview</button>
          </section>
        </div>
      )}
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
                  <button
                    type="button"
                    className="organisation-secondary-action"
                    onClick={() => setIsConsultancyDetails(true)}
                  >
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
