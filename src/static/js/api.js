/**
 * api.js — thin wrapper around the editor REST API
 */
const API = (() => {
  const BASE = '';

  async function request(method, path, body) {
    const opts = {
      method,
      headers: { 'Content-Type': 'application/json' },
    };
    if (body !== undefined) opts.body = JSON.stringify(body);
    const res = await fetch(BASE + path, opts);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    return res.json();
  }

  return {
    getProjects: () => request('GET', '/api/projects'),
    getProject: (name) => request('GET', `/api/projects/${encodeURIComponent(name)}`),
    getProjectOriginal: (name) => request('GET', `/api/projects/${encodeURIComponent(name)}/original`),
    saveProject: (name, data) => request('POST', `/api/projects/${encodeURIComponent(name)}/save`, data),
    chat: (body) => request('POST', '/api/chat', body),
  };
})();
