const API = '/api/v1';
let token = sessionStorage.getItem('medfusion-token') || '';
export function setToken(value) { token = value; value ? sessionStorage.setItem('medfusion-token', value) : sessionStorage.removeItem('medfusion-token'); }
export async function request(path, options = {}) {
  const headers = { ...options.headers };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body && !(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const response = await fetch(API + path, {...options, headers});
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const detail = error.detail;
    throw new Error(typeof detail === 'string' ? detail : detail?.message || (Array.isArray(detail) ? detail.map(e => e.msg).join('; ') : `Request failed (${response.status})`));
  }
  return response.status === 204 ? null : response.json();
}
export async function download(path, filename) {
  const response = await fetch(API + path, {headers: {Authorization: `Bearer ${token}`}});
  if (!response.ok) throw new Error('Download failed. Check backend storage and permissions.');
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename; anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
