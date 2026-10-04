// Empty base = same origin (the Vite dev server proxies to the backend).
// Set VITE_API_BASE_URL (e.g. http://192.168.1.20:8000) when the dashboard is hosted elsewhere.
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export const apiUrl = (path) => `${API_BASE}${path}`

export function wsUrl(path) {
  const url = new URL(apiUrl(path), window.location.href)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return url.toString()
}
