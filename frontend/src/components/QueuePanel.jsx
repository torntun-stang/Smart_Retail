import { useState } from 'react'
import { apiUrl } from '../lib/api.js'
import { formatWait } from '../lib/format.js'
import StatCard from './StatCard.jsx'

const LEVEL = {
  short: { text: 'คิวสั้น', tone: 'ink' },
  medium: { text: 'คิวปานกลาง', tone: 'ink' },
  long: { text: 'คิวยาว', tone: 'accent' },
}

function Trend({ history }) {
  const peak = Math.max(1, ...history.map((p) => p.length))
  return (
    <div className="queue-trend" role="img" aria-label="จำนวนคนในคิวย้อนหลัง">
      {history.length === 0 && <span className="chart-empty">กำลังเก็บข้อมูล…</span>}
      {history.map((p) => (
        <i key={p.t} style={{ height: `max(${(p.length / peak) * 100}%, 3px)` }} title={`${p.length} คน`} />
      ))}
    </div>
  )
}

export default function QueuePanel({ queue, connection }) {
  const online = connection === 'live' || connection === 'polling'
  const [failed, setFailed] = useState(false)
  const [switching, setSwitching] = useState(null)

  const select = async (id) => {
    if (id === queue?.active) return
    setSwitching(id)
    try {
      await fetch(apiUrl('/api/queue/source'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
      })
    } finally {
      setSwitching(null)
    }
  }

  const [qw, qh] = (queue?.resolution ?? '').split('x').map(Number)
  const ratio = qw && qh ? `${qw} / ${qh}` : '16 / 9'
  const active = switching ?? queue?.active
  const level = LEVEL[queue?.level] ?? LEVEL.short
  const error = !online ? 'ไม่สามารถเชื่อมต่อ backend ได้' : queue?.error
  const showVideo = online && !failed && !queue?.error

  return (
    <section className="card" id="queue">
      <header className="card-head">
        <h2 className="card-title">คิวหน้าร้าน — วิเคราะห์จากวิดีโอ</h2>
        {queue?.label && <span className="mono-note">{queue.label}</span>}
      </header>

      <div className="queue-tabs" role="tablist" aria-label="เลือกวิดีโอคิว">
        {(queue?.videos ?? []).map((v) => (
          <button
            key={v.id}
            type="button"
            role="tab"
            aria-selected={v.id === active}
            className={`queue-tab${v.id === active ? ' is-active' : ''}`}
            onClick={() => select(v.id)}
          >
            {v.tab ?? v.id}
          </button>
        ))}
      </div>

      <div className="camera-body queue-body">
        <div className="video-frame" style={{ aspectRatio: ratio }}>
          {showVideo ? (
            <img
              src={apiUrl('/queue_feed')}
              alt={`วิดีโอคิว ${queue?.label ?? ''} พร้อมกรอบโซนคิวและคนที่ตรวจจับ`}
              onError={() => setFailed(true)}
            />
          ) : (
            <div className="video-placeholder">
              <strong>ไม่พบวิดีโอคิว</strong>
              <span>{error ?? 'กำลังเชื่อมต่อ…'}</span>
              {failed && online && (
                <button type="button" className="queue-tab" onClick={() => setFailed(false)}>ลองใหม่</button>
              )}
            </div>
          )}
        </div>

        <aside className="camera-side">
          <div className="stats queue-stats">
            <StatCard label="คนในคิว" value={queue ? `${queue.length} คน` : '–'} tone={level.tone} />
            <StatCard label="รอประมาณ" value={queue ? formatWait(queue.wait_sec) : '–'} tone={level.tone} />
          </div>

          <h3 className="panel-title">แนวโน้มจำนวนคน (1 นาทีล่าสุด)</h3>
          <Trend history={queue?.history ?? []} />

          <dl className="stream-meta">
            <div><dt>ระดับคิว</dt><dd>{queue ? level.text : '–'}</dd></div>
            <div><dt>สูงสุดในคลิปนี้</dt><dd>{queue ? `${queue.peak_length} คน` : '–'}</dd></div>
            <div><dt>คนที่ตรวจพบทั้งภาพ</dt><dd>{queue ? `${queue.persons_detected} คน` : '–'}</dd></div>
            <div><dt>เวลาบริการต่อคน</dt><dd>{queue ? `${queue.service_sec} วิ` : '–'}</dd></div>
          </dl>

          <p className="camera-note">
            กรอบแดง = คนที่อยู่ในโซนคิว · กรอบเทา = คนนอกโซน · เวลารอ = จำนวนคน × เวลาบริการต่อคน
          </p>
        </aside>
      </div>
    </section>
  )
}
