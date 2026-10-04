import { formatClock } from '../lib/format.js'

export default function LiveBadge({ connection, updatedAt }) {
  const online = connection === 'live' || connection === 'polling'
  const text = online
    ? `LIVE ${updatedAt ? formatClock(updatedAt) : '--:--'}`
    : connection === 'connecting' ? 'CONNECTING' : 'OFFLINE'

  return (
    <span
      className={`live-badge${online ? ' is-online' : ''}`}
      title={connection === 'polling' ? 'WebSocket หลุด ใช้การดึงข้อมูลทุก 2 วินาทีแทน' : undefined}
    >
      {text}
    </span>
  )
}
