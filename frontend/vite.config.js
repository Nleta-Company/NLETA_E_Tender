import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

const envDir = fileURLToPath(new URL('../', import.meta.url));

function getUrlDetails(value) {
  if (!value) {
    return { origin: null, pathname: null };
  }

  try {
    const url = new URL(value);
    return { origin: url.origin, pathname: url.pathname };
  } catch {
    return { origin: null, pathname: null };
  }
}

export default defineConfig(({ command, mode }) => {
  const modeEnv = loadEnv(mode, envDir, 'VITE_');
  const apiBaseUrlFromProcess = process.env.VITE_API_BASE_URL;
  const frontendUrlFromProcess = process.env.VITE_FRONTEND_URL;
  const apiBaseUrl = apiBaseUrlFromProcess || modeEnv.VITE_API_BASE_URL;
  const frontendUrl = frontendUrlFromProcess || modeEnv.VITE_FRONTEND_URL;
  const apiBaseUrlSource = apiBaseUrlFromProcess
    ? 'process.env'
    : modeEnv.VITE_API_BASE_URL !== undefined ? 'loadEnv' : 'unset';
  const frontendUrlSource = frontendUrlFromProcess
    ? 'process.env'
    : modeEnv.VITE_FRONTEND_URL !== undefined ? 'loadEnv' : 'unset';

  if (command === 'build') {
    const apiDetails = getUrlDetails(apiBaseUrl);
    const frontendDetails = getUrlDetails(frontendUrl);

    console.info('[vite-env-diagnostic]', JSON.stringify({
      VITE_API_BASE_URL: { source: apiBaseUrlSource, ...apiDetails },
      VITE_FRONTEND_URL: { source: frontendUrlSource, ...frontendDetails },
      originsMatch: apiDetails.origin === null || frontendDetails.origin === null
        ? null
        : apiDetails.origin === frontendDetails.origin,
    }));
  }

  if (command === 'build' && !apiBaseUrl) {
    throw new Error('Set VITE_API_BASE_URL to the frontend origin before creating a production build.');
  }
  if (command === 'build') {
    let apiUrl;
    try {
      apiUrl = new URL(apiBaseUrl);
    } catch {
      throw new Error('VITE_API_BASE_URL must be an absolute HTTP(S) URL.');
    }
    if (!['http:', 'https:'].includes(apiUrl.protocol)) {
      throw new Error('VITE_API_BASE_URL must use HTTP or HTTPS.');
    }
    if (apiUrl.search || apiUrl.hash || !['', '/', '/api', '/api/'].includes(apiUrl.pathname)) {
      throw new Error('VITE_API_BASE_URL must be a frontend origin, optionally ending in /api.');
    }
    if (['localhost', '127.0.0.1', '::1'].includes(apiUrl.hostname)) {
      throw new Error('Production builds cannot target localhost; use the frontend origin and Vercel API proxy.');
    }
    if (frontendUrl) {
      let frontendOrigin;
      try {
        frontendOrigin = new URL(frontendUrl).origin;
      } catch {
        throw new Error('VITE_FRONTEND_URL must be an absolute HTTP(S) URL.');
      }
      // if (apiUrl.origin !== frontendOrigin) {
      //   throw new Error('VITE_API_BASE_URL must match VITE_FRONTEND_URL to use the same-origin API proxy.');
      // }
    }
  }

  return {
    plugins: [react()],
    envDir,
    envPrefix: 'VITE_',
    server: {
      host: 'localhost',
      port: 5173,
      strictPort: true,
    },
  };
});
