import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// The dev server proxies API, WebSocket and MJPEG requests to the FastAPI backend,
// so the dashboard can use same-origin URLs (also works when opened from another device on the LAN).
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), ''), ...process.env }
  const backend = env.BACKEND_URL || 'http://localhost:8000'

  const proxy = {
    '/api': backend,
    '/video_feed': backend,
    '/queue_feed': backend,
    '/ws': { target: backend.replace(/^http/, 'ws'), ws: true },
  }

  return {
    plugins: [react()],
    server: { host: true, port: 5173, proxy },
    preview: { host: true, port: 4173, proxy },
  }
})
