import axios from 'axios';
import { env } from '../../config/env';

const organisationApi = axios.create({
  baseURL: env.authApiBaseUrl || (typeof window === 'undefined'
    ? 'http://127.0.0.1:8000/api'
    : `http://${window.location.hostname}:8000/api`),
  timeout: 15000,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
});

async function csrfRequest(method, path, data) {
  const { data: csrf } = await organisationApi.get('/auth/csrf/');
  if (!csrf.csrfToken) throw new Error('Could not initialize a secure organisation request.');

  return (await organisationApi.request({
    method,
    url: path,
    data,
    headers: { 'X-CSRFToken': csrf.csrfToken },
  })).data;
}

export function organisationGet(path) {
  return organisationApi.get(path).then(({ data }) => data);
}

export function organisationDownload(path) {
  return organisationApi.get(path, { responseType: 'blob' }).then(({ data }) => data);
}

export function organisationWrite(method, path, data) {
  return csrfRequest(method, path, data);
}

export function organisationUpload(path, formData, method = 'post') {
  return organisationApi.get('/auth/csrf/').then(({ data: csrf }) =>
    organisationApi.request({
      method,
      url: path,
      data: formData,
      headers: {
        'X-CSRFToken': csrf.csrfToken,
        'Content-Type': 'multipart/form-data',
      },
    }),
  ).then(({ data }) => data);
}
