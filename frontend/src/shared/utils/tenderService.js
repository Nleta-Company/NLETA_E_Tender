import axios from 'axios';
import { apiFileUrl, env } from '../../config/env';

const api = axios.create({
  baseURL: env.apiBaseUrl,
  timeout: 10000,
});

function formatTenderDate(value) {
  if (!value) return 'Not set';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  }).format(date);
}

function formatEstimatedValue(value) {
  if (value === null || value === undefined || value === '') return 'Not specified';
  const amount = Number(value);
  if (!Number.isFinite(amount)) return String(value);
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(amount);
}

export function normalizeTender(tender) {
  const tenderStatus = tender.phase === 'upcoming'
    ? 'Upcoming'
    : tender.phase === 'result'
      ? 'Awarded'
      : tender.phase === 'result_pending'
        ? 'Closed'
        : 'Open';
  const publicLocation = tender.organisation_district
    || tender.project_location
    || tender.organisation_state
    || 'Location not specified';
  return {
    ...tender,
    id: String(tender.id),
    apiStatus: tender.status,
    status: tenderStatus,
    title: tender.tender_title,
    organization: tender.organisation_name,
    location: publicLocation,
    lastDate: formatTenderDate(tender.bid_submission_deadline),
    tenderNo: tender.tender_reference,
    value: formatEstimatedValue(tender.estimated_value),
    image: apiFileUrl(tender.organisation_logo_url || ''),
  };
}

export async function getTenders({ page = 1, category = '', search = '', tenderType = '', location = '', status = '' } = {}) {
  const params = { page };
  if (category) params.category = category;
  if (search) params.search = search;
  if (tenderType) params.tender_type = tenderType;
  if (location) params.location = location;
  if (status) params.status = status;

  const { data } = await api.get('/public/tenders/', { params });
  const results = Array.isArray(data) ? data : data.results || [];
  return {
    count: Array.isArray(data) ? results.length : data.count ?? results.length,
    next: Array.isArray(data) ? null : data.next || null,
    results: results.map(normalizeTender),
  };
}

export async function getTenderById(id) {
  const { data } = await api.get(`/public/tenders/${id}/`);
  return normalizeTender(data.tender);
}
