import axios from 'axios';
import { env } from '../../config/env';

const defaultAuthApiBaseUrl = typeof window === 'undefined'
  ? 'http://127.0.0.1:8000/api'
  : `http://${window.location.hostname}:8000/api`;

const authApi = axios.create({
  baseURL: env.authApiBaseUrl || defaultAuthApiBaseUrl,
  timeout: 10000,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
});

async function postWithCsrf(path, payload) {
  const { data } = await authApi.get('/auth/csrf/');
  const csrfToken = data.csrfToken;
  if (!csrfToken) {
    throw new Error('Could not initialize a secure request. Reload the page and try again.');
  }

  return (await authApi.post(path, payload, {
    headers: { 'X-CSRFToken': csrfToken },
  })).data;
}

export function registerAccount(payload) {
  return postWithCsrf('/auth/register/', payload);
}

export function verifyOtp(payload) {
  return postWithCsrf('/auth/verify-otp/', payload);
}

export function resendOtp(payload) {
  return postWithCsrf('/auth/resend-otp/', payload);
}

export function loginRequest(payload) {
  return postWithCsrf('/auth/login/', payload);
}

export function logoutRequest() {
  return postWithCsrf('/auth/logout/', {});
}

export async function getCurrentUser() {
  return (await authApi.get('/auth/session/')).data;
}

export function getApiErrorMessage(error) {
  if (axios.isAxiosError(error)) {
    const response = error.response;
    const detail = response?.data?.detail;
    if (typeof detail === 'string') return detail;

    const errors = response?.data?.errors;
    if (errors && typeof errors === 'object') {
      return Object.values(errors).flat().join(' ');
    }

    if (!response) {
      return 'Cannot reach the authentication service. Check the Django server and API URL.';
    }
    return `The authentication request failed (${response.status}). Please try again.`;
  }

  return error instanceof Error ? error.message : 'An unexpected authentication error occurred.';
}
