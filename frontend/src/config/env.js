const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL
  || import.meta.env.VITE_AUTH_API_BASE_URL
  || '';

const defaultAuthApiBaseUrl = import.meta.env.DEV
  ? '/api'
  : configuredApiBaseUrl;

export const env = {
  apiBaseUrl: configuredApiBaseUrl,
  authApiBaseUrl: import.meta.env.VITE_AUTH_API_BASE_URL || defaultAuthApiBaseUrl,
  frontendUrl: import.meta.env.VITE_FRONTEND_URL || '',
  appName: import.meta.env.VITE_APP_NAME || 'NLETA e-Tender',
};
