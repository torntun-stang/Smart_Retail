export function formatClock(epochSec, { seconds = false } = {}) {
  return new Date(epochSec * 1000).toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    ...(seconds && { second: '2-digit' }),
  })
}

export function formatDuration(sec) {
  if (sec % 3600 === 0) return `${sec / 3600} ชั่วโมง`
  if (sec % 60 === 0) return `${sec / 60} นาที`
  return `${sec} วินาที`
}

export const formatPct = (value) => `${Math.round(value)}%`
