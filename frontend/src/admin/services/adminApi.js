import axios from 'axios';
import { env } from '../../config/env';

const adminApi = axios.create({
  baseURL: env.authApiBaseUrl || (typeof window === 'undefined'
    ? 'http://127.0.0.1:8000/api'
    : `http://${window.location.hostname}:8000/api`),
  timeout: 15000,
  withCredentials: true,
});

async function csrfRequest(method, path, data, requestOptions = {}) {
  const { data: csrf } = await adminApi.get('/auth/csrf/');
  if (!csrf.csrfToken) throw new Error('Could not initialize an Admin request.');
  const headers = { 'X-CSRFToken': csrf.csrfToken };
  if (!(typeof FormData !== 'undefined' && data instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }
  return (await adminApi.request({
    method,
    url: path,
    data,
    headers,
    ...requestOptions,
  })).data;
}

export function adminGet(path) {
  return adminApi.get(path).then(({ data }) => data);
}

export function adminDownload(path) {
  return adminApi.get(path, { responseType: 'blob' }).then(({ data }) => data);
}

export function adminFileUrl(fileUrl) {
  if (!fileUrl) return '';
  const apiBase = new URL(adminApi.defaults.baseURL, window.location.origin);
  const file = new URL(fileUrl, apiBase);
  if (file.pathname.startsWith('/api/')) {
    return `${apiBase.origin}${file.pathname}${file.search}${file.hash}`;
  }
  return file.href;
}

export function adminPost(path, data, requestOptions) {
  return csrfRequest('post', path, data, requestOptions);
}

export function adminPatch(path, data) {
  return csrfRequest('patch', path, data);
}

export function adminUpload(path, data) {
  return csrfRequest('post', path, data);
}

export function adminDelete(path) {
  return csrfRequest('delete', path);
}
