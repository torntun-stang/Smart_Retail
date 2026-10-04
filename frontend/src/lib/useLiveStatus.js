import { useEffect, useState } from 'react'
import { apiUrl, wsUrl } from './api.js'

const RECONNECT_MS = 3000
const POLL_MS = 2000

/**
 * Live dashboard data from the backend.
 * Uses the /ws push stream, and polls /api/status while the socket is down.
 * connection: 'connecting' | 'live' | 'polling' | 'offline'
 */
export function useLiveStatus() {
  const [status, setStatus] = useState(null)
  const [connection, setConnection] = useState('connecting')

  useEffect(() => {
    let socket = null
    let reconnectTimer = null
    let disposed = false

    const poll = async () => {
      try {
        const res = await fetch(apiUrl('/api/status'))
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = await res.json()
        if (!disposed) {
          setStatus(data)
          setConnection('polling')
        }
      } catch {
        if (!disposed) setConnection('offline')
      }
    }

    const connect = () => {
      socket = new WebSocket(wsUrl('/ws'))
      socket.onopen = () => setConnection('live')
      socket.onmessage = (event) => {
        try {
          setStatus(JSON.parse(event.data))
        } catch {
          // ignore malformed frames
        }
      }
      socket.onclose = () => {
        if (disposed) return
        poll()
        reconnectTimer = setTimeout(connect, RECONNECT_MS)
      }
    }

    connect()
    const pollTimer = setInterval(() => {
      if (socket?.readyState !== WebSocket.OPEN) poll()
    }, POLL_MS)

    return () => {
      disposed = true
      clearTimeout(reconnectTimer)
      clearInterval(pollTimer)
      socket?.close()
    }
  }, [])

  return { status, connection }
}
