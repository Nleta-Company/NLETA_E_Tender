import axios from 'axios';
import { env } from '../../config/env';

const investorApi = axios.create({
  baseURL: env.authApiBaseUrl || (typeof window === 'undefined'
    ? 'http://127.0.0.1:8000/api'
    : `http://${window.location.hostname}:8000/api`),
  timeout: 15000,
  withCredentials: true,
});

async function csrfRequest(method, path, data) {
  const { data: csrf } = await investorApi.get('/auth/csrf/');
  if (!csrf.csrfToken) throw new Error('Could not initialize Investor request.');
  return (await investorApi.request({
    method,
    url: path,
    data,
    headers: {
      'X-CSRFToken': csrf.csrfToken,
      'Content-Type': 'application/json',
    },
  })).data;
}

export function investorGet(path) {
  return investorApi.get(path).then(({ data }) => data);
}

export function investorDownload(path) {
  return investorApi.get(path, { responseType: 'blob' }).then(({ data }) => data);
}

export function investorPost(path, data) {
  return csrfRequest('post', path, data);
}

export function investorPatch(path, data) {
  return csrfRequest('patch', path, data);
}

export function investorDelete(path) {
  return csrfRequest('delete', path, {});
}

export function investorUpload(path, formData) {
  return investorApi.get('/auth/csrf/').then(({ data: csrf }) =>
    investorApi.post(path, formData, {
      headers: {
        'X-CSRFToken': csrf.csrfToken,
        'Content-Type': 'multipart/form-data',
      },
    }),
  ).then(({ data }) => data);
}
