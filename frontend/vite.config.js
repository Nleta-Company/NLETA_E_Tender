import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

const envDir = fileURLToPath(new URL('../', import.meta.url));

export default defineConfig(({ command, mode }) => {
  const modeEnv = loadEnv(mode, envDir, 'VITE_');
  const apiBaseUrl = process.env.VITE_API_BASE_URL || modeEnv.VITE_API_BASE_URL;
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
    const frontendUrl = process.env.VITE_FRONTEND_URL || modeEnv.VITE_FRONTEND_URL;
    if (frontendUrl) {
      let frontendOrigin;
      try {
        frontendOrigin = new URL(frontendUrl).origin;
      } catch {
        throw new Error('VITE_FRONTEND_URL must be an absolute HTTP(S) URL.');
      }
      if (apiUrl.origin !== frontendOrigin) {
        throw new Error('VITE_API_BASE_URL must match VITE_FRONTEND_URL to use the same-origin API proxy.');
      }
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
