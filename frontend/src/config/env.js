function normalizeApiBaseUrl(value) {
  if (!value) {
    if (import.meta.env.DEV) return 'http://localhost:8000/api';
    throw new Error('VITE_API_BASE_URL must be configured for this environment.');
  }

  let url;
  try {
    url = new URL(value);
  } catch {
    throw new Error('VITE_API_BASE_URL must be a valid absolute HTTP(S) URL.');
  }

  if (!['http:', 'https:'].includes(url.protocol)) {
    throw new Error('VITE_API_BASE_URL must use HTTP or HTTPS.');
  }
  if (url.search || url.hash || !['', '/', '/api', '/api/'].includes(url.pathname)) {
    throw new Error('VITE_API_BASE_URL must be a backend origin, optionally ending in /api.');
  }

  return `${url.origin}/api`;
}

const apiBaseUrl = import.meta.env.PROD
  ? `${window.location.origin}/api`
  : normalizeApiBaseUrl(import.meta.env.VITE_API_BASE_URL);

export function apiFileUrl(fileUrl) {
  if (!fileUrl) return '';

  const apiBase = new URL(apiBaseUrl);
  const file = new URL(fileUrl, apiBase);
  if (file.pathname.startsWith('/api/')) {
    return `${apiBase.origin}${file.pathname}${file.search}${file.hash}`;
  }
  return file.href;
}

export const env = {
  apiBaseUrl,
  frontendUrl: import.meta.env.VITE_FRONTEND_URL || '',
  appName: import.meta.env.VITE_APP_NAME || 'NLETA e-Tender',
};
