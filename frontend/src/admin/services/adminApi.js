import axios from 'axios';
import { apiFileUrl, env } from '../../config/env';

const adminApi = axios.create({
  baseURL: env.apiBaseUrl,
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
  return apiFileUrl(fileUrl);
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
