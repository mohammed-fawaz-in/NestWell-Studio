// thin wrapper around fetch. every call goes through here so csrf + error handling live in one spot

export class ApiError extends Error {
  constructor(message, status = 0, errors = null) {
    super(message);
    this.status = status;
    this.errors = errors || {};
  }
}

const csrfToken = () => document.querySelector('meta[name="csrf-token"]')?.content || '';

export async function api(url, { method = 'GET', body, form, params } = {}) {
  if (params) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    const s = qs.toString();
    if (s) url += (url.includes('?') ? '&' : '?') + s;
  }
  const opts = { method, credentials: 'same-origin', headers: { Accept: 'application/json' } };
  if (method !== 'GET') opts.headers['X-CSRFToken'] = csrfToken();
  if (form) {
    opts.body = form; // FormData, browser sets the multipart boundary itself
  } else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }

  let res;
  try {
    res = await fetch(url, opts);
  } catch {
    throw new ApiError('Network problem. Check your connection and try again.');
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* not json, handled below */
  }
  if (!res.ok || !data || data.ok === false) {
    throw new ApiError(data?.error || `Something went wrong (${res.status}).`, res.status, data?.errors);
  }
  return data;
}

export const get = (url, params) => api(url, { params });
export const post = (url, body) => api(url, { method: 'POST', body });
export const put = (url, body) => api(url, { method: 'PUT', body });
export const del = (url) => api(url, { method: 'DELETE' });
