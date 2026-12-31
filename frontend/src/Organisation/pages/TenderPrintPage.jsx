import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { FiDownload, FiEye, FiFileText } from 'react-icons/fi';
import { organisationDownload, organisationGet } from '../../shared/auth/organisationApi';
import {
  buildAttachmentFilename,
  triggerBlobDownload,
} from '../../shared/utils/tenderDocuments';

const tenderSections = [
  {
    title: 'Tender overview',
    fields: [
      ['Work category', 'work_category'],
      ['Tender type', 'tender_type'],
      ['Project name', 'project_name'],
      ['Project location', 'project_location'],
      ['Site address', 'site_address'],
      ['Department / division', 'department_division'],
      ['Contact person', 'contact_person'],
      ['Contact email', 'contact_email'],
      ['Contact number', 'contact_number'],
      ['Description', 'description'],
    ],
  },
  {
    title: 'Scope of work',
    fields: [
      ['Scope category', 'scope_category'],
      ['Detailed work description', 'detailed_work_description'],
      ['Maintenance frequency', 'maintenance_frequency'],
      ['Breakdown response requirements', 'breakdown_response_requirements'],
      ['Emergency support requirements', 'emergency_support_requirements'],
      ['Expected deliverables', 'expected_deliverables'],
    ],
  },
  {
    title: 'Technical requirements',
    fields: [
      ['Technical specifications', 'technical_specifications'],
      ['Safety requirements', 'safety_requirements'],
      ['Performance requirements', 'performance_requirements'],
      ['Inspection requirements', 'inspection_requirements'],
      ['Special conditions', 'special_conditions'],
    ],
  },
  {
    title: 'Eligibility and documents',
    fields: [
      ['Minimum experience', 'minimum_experience'],
      ['Similar work experience', 'similar_work_experience'],
      ['Required licences', 'required_licences'],
      ['Technical manpower', 'technical_manpower'],
      ['Required certifications', 'required_certifications'],
      ['Financial eligibility', 'financial_eligibility'],
      ['Other eligibility', 'other_eligibility'],
      ['Required documents', 'required_documents'],
    ],
  },
  {
    title: 'Commercial details',
    fields: [
      ['Estimated value', 'estimated_value'],
      ['Tender fee', 'tender_fee'],
      ['EMD amount', 'emd_amount'],
      ['EMD exemption conditions', 'emd_exemption_conditions'],
      ['Contract duration', 'contract_duration'],
      ['Payment terms', 'payment_terms'],
      ['Applicable taxes', 'applicable_taxes'],
      ['Commercial conditions', 'commercial_conditions'],
    ],
  },
  {
    title: 'Important dates',
    fields: [
      ['Publication date', 'publication_date'],
      ['Document download start', 'document_download_start'],
      ['Document download end', 'document_download_end'],
      ['Pre-bid meeting', 'pre_bid_meeting'],
      ['Clarification deadline', 'clarification_deadline'],
      ['Bid submission start', 'bid_submission_start'],
      ['Bid submission deadline', 'bid_submission_deadline'],
      ['Technical bid opening', 'technical_bid_opening'],
      ['Financial bid opening', 'financial_bid_opening'],
    ],
  },
  {
    title: 'Terms and conditions',
    fields: [
      ['General terms', 'general_terms'],
      ['Contract conditions', 'contract_conditions'],
      ['Warranty', 'warranty'],
      ['Penalties', 'penalties'],
      ['Delay conditions', 'delay_conditions'],
      ['Safety responsibilities', 'safety_responsibilities'],
      ['Terms confirmed', 'terms_confirmed'],
    ],
  },
];

const dateFields = new Set([
  'publication_date',
  'document_download_start',
  'document_download_end',
  'pre_bid_meeting',
  'clarification_deadline',
  'bid_submission_start',
  'bid_submission_deadline',
  'technical_bid_opening',
  'financial_bid_opening',
]);

const currencyFields = new Set(['estimated_value', 'tender_fee', 'emd_amount']);

function isProvided(value) {
  return value !== null
    && value !== undefined
    && value !== ''
    && (!Array.isArray(value) || value.length > 0);
}

function humanize(value) {
  return String(value || '')
    .replaceAll('_', ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatTenderDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const options = {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  };
  if (value.includes('T')) {
    options.hour = '2-digit';
    options.minute = '2-digit';
  }
  return new Intl.DateTimeFormat('en-IN', options).format(date);
}

function TenderFieldValue({ field, value }) {
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (dateFields.has(field)) return formatTenderDate(value);
  if (currencyFields.has(field)) return `₹${value}`;
  if (field === 'status') return humanize(value);
  if (Array.isArray(value)) {
    return (
      <ul>
        {value.map((item, index) => (
          <li key={`${field}-${index}`}>
            {typeof item === 'object' && item !== null
              ? Object.entries(item).map(([key, itemValue]) => `${humanize(key)}: ${itemValue}`).join(' · ')
              : String(item)}
          </li>
        ))}
      </ul>
    );
  }
  return String(value);
}

function TenderFields({ tender, fields }) {
  const providedFields = fields.filter(([, field]) => isProvided(tender[field]));
  if (!providedFields.length) return null;

  return (
    <dl className="organisation-tender-print-fields">
      {providedFields.map(([label, field]) => (
        <div className="organisation-tender-print-field" key={field}>
          <dt>{label}</dt>
          <dd><TenderFieldValue field={field} value={tender[field]} /></dd>
        </div>
      ))}
    </dl>
  );
}

function TenderEquipment({ equipment }) {
  if (!equipment?.length) return null;
  const fields = [
    ['Quantity', 'quantity'],
    ['Manufacturer', 'manufacturer'],
    ['Model', 'model'],
    ['Rated capacity', 'rated_capacity'],
    ['Floors / stops', 'floors_stops'],
    ['Installation year', 'installation_year'],
    ['Machine type', 'machine_type'],
    ['Existing condition', 'existing_condition'],
    ['Site details', 'site_details'],
  ];

  return (
    <section className="organisation-tender-print-section">
      <h2>Equipment</h2>
      {equipment.map((item, index) => (
        <div className="organisation-tender-print-equipment" key={item.id || index}>
          <h3>{item.equipment_type || `Equipment item ${index + 1}`}</h3>
          <TenderFields tender={item} fields={fields} />
        </div>
      ))}
    </section>
  );
}

function TenderAttachments({ tender, attachments, onDownload, downloadingId }) {
  if (!attachments?.length) return null;
  return (
    <section className="organisation-tender-print-section">
      <h2>Uploaded Tender Documents</h2>
      <ul className="organisation-tender-print-attachments">
        {attachments.map((attachment) => (
          <li key={attachment.id}>
            <strong>{attachment.title}</strong>
            {attachment.category && <span>{attachment.category}</span>}
            {attachment.uploaded_at && <span>Uploaded {formatTenderDate(attachment.uploaded_at)}</span>}
            <span className="organisation-tender-print-attachment-actions">
              <Link
                className="organisation-secondary-action"
                to={`/organisation/tenders/${tender.id}/document?attachment=${attachment.id}`}
              >
                <FiEye aria-hidden="true" /> View
              </Link>
              <button
                type="button"
                className="organisation-secondary-action"
                disabled={downloadingId === attachment.id}
                onClick={() => onDownload(attachment)}
              >
                <FiDownload aria-hidden="true" /> {downloadingId === attachment.id ? 'Downloading…' : 'Download'}
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function TenderPrintPage() {
  const { tenderId } = useParams();
  const [tender, setTender] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [downloadingId, setDownloadingId] = useState(null);

  async function handleDownloadAttachment(attachment) {
    if (!tender || downloadingId) return;
    setDownloadingId(attachment.id);
    try {
      const blob = await organisationDownload(
        `/organisation/tenders/${tender.id}/document/?attachment_id=${attachment.id}&download=1`,
      );
      triggerBlobDownload(blob, buildAttachmentFilename(tender, attachment));
    } catch (downloadError) {
      setError(downloadError.response?.data?.detail || 'Could not download this tender document.');
    } finally {
      setDownloadingId(null);
    }
  }

  useEffect(() => {
    let active = true;
    organisationGet(`/organisation/tenders/${tenderId}/`)
      .then((result) => {
        if (active) setTender(result);
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.response?.data?.detail || 'Could not load tender details.');
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => { active = false; };
  }, [tenderId]);

  return (
    <div className="organisation-page organisation-page--tender-print">
      <div className="organisation-tender-print-actions">
        <Link className="organisation-secondary-action" to="/organisation/tenders">Back to My Tenders</Link>
        {tender && (
          <button type="button" className="organisation-primary-action" onClick={() => window.print()}>
            <FiDownload aria-hidden="true" /> Save as PDF
          </button>
        )}
      </div>
      {isLoading ? (
        <p className="organisation-tender-print-loading" role="status">Loading tender details…</p>
      ) : error ? (
        <div className="organisation-tender-print-error" role="alert">{error}</div>
      ) : tender ? (
        <article className="organisation-tender-print-document">
          <header className="organisation-tender-print-header">
            <span><FiFileText aria-hidden="true" /> NLETA e-Tender · Tender Details</span>
            <h1>{tender.tender_title || 'Tender details'}</h1>
            <p><strong>Reference:</strong> {tender.tender_reference || 'Not available'}</p>
            <p><strong>Status:</strong> {humanize(tender.status || 'Not available')}</p>
            {tender.created_at && <p><strong>Created:</strong> {formatTenderDate(tender.created_at)}</p>}
          </header>
          {tenderSections.map((section) => (
            <section className="organisation-tender-print-section" key={section.title}>
              <h2>{section.title}</h2>
              <TenderFields tender={tender} fields={section.fields} />
            </section>
          ))}
          <TenderEquipment equipment={tender.equipment} />
          <TenderAttachments
            tender={tender}
            attachments={tender.attachments}
            onDownload={handleDownloadAttachment}
            downloadingId={downloadingId}
          />
        </article>
      ) : null}
    </div>
  );
}
