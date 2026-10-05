import { useState } from 'react'
import { apiUrl } from '../lib/api.js'
import { STATUS_TEXT, stateHint } from '../lib/tables.js'

function frameSize(resolution) {
  const [w, h] = (resolution ?? '').split('x').map(Number)
  return w && h ? { ratio: `${w} / ${h}`, portrait: h >= w } : { ratio: '9 / 16', portrait: true }
}

function DebounceBar({ table, thresholds }) {
  if (table.state === 'CONFIRMING') {
    return <progress className="debounce" value={table.dwell_sec} max={thresholds.dwell_sec} />
  }
  if (table.state === 'CLEARING') {
    return <progress className="debounce" value={thresholds.clear_sec - table.clearance_sec} max={thresholds.clear_sec} />
  }
  return null
}

const TRACKING_TEXT = { on: 'ตามกล้องอยู่', holding: 'ใช้ตำแหน่งล่าสุด', off: 'ปิด (กรอบคงที่)' }

export default function CameraPanel({ zoneId, zone, tables, stream, summary, thresholds, connection }) {
  const online = connection === 'live' || connection === 'polling'
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [wasOnline, setWasOnline] = useState(online)

  // Reconnect the MJPEG stream when the backend comes back
  if (online !== wasOnline) {
    setWasOnline(online)
    if (online) {
      setFailed(false)
      setAttempt((n) => n + 1)
    }
  }

  const frame = frameSize(stream?.resolution)
  const error = !online ? 'ไม่สามารถเชื่อมต่อ backend ได้' : stream?.error
  const showVideo = online && !failed && !stream?.error

  return (
    <section className="card">
      <header className="card-head">
        <h2 className="card-title">ภาพจากกล้อง — {zone}</h2>
        {stream?.source && (
          <span className="mono-note">
            {stream.source}
            {stream.fps ? ` · ${stream.fps.toFixed(0)} FPS` : ''}
          </span>
        )}
      </header>

      <div className={`camera-body${frame.portrait ? '' : ' is-landscape'}`}>
        <div className="video-frame" style={{ aspectRatio: frame.ratio }}>
          {showVideo ? (
            <img
              key={attempt}
              src={`${apiUrl('/video_feed')}?zone=${encodeURIComponent(zoneId)}&v=${attempt}`}
              alt={`ภาพกล้อง CCTV ${zone} พร้อมกรอบโต๊ะที่ตรวจจับ`}
              onError={() => setFailed(true)}
            />
          ) : (
            <div className="video-placeholder">
              <strong>ไม่พบสัญญาณกล้อง</strong>
              <span>{error ?? 'กำลังเชื่อมต่อสตรีมใหม่…'}</span>
            </div>
          )}
        </div>

        <aside className="camera-side">
          <h3 className="panel-title">สถานะรายโต๊ะ</h3>
          <ul className="table-list">
            {tables.map((table) => (
              <li key={table.id} className="table-row">
                <i className={`swatch ${table.status === 'Empty' ? 'swatch-free' : 'swatch-busy'}`} />
                <div className="table-row-main">
                  <div className="table-row-title">
                    <span>{table.label}</span>
                    <small>{table.name}</small>
                  </div>
                  <div className="table-row-state">
                    {stateHint(table, thresholds) ?? STATUS_TEXT[table.status]}
                  </div>
                  {thresholds && <DebounceBar table={table} thresholds={thresholds} />}
                </div>
              </li>
            ))}
          </ul>

          <dl className="stream-meta">
            <div><dt>คนที่ตรวจพบ</dt><dd>{summary?.persons_detected ?? '–'} คน</dd></div>
            <div><dt>ความละเอียด</dt><dd>{stream?.resolution ?? '–'}</dd></div>
            <div><dt>โมเดล</dt><dd>{stream?.detector_ready ? stream.model : 'กำลังโหลด…'}</dd></div>
            <div><dt>อุปกรณ์ประมวลผล</dt><dd>{stream?.device ?? '–'}</dd></div>
            <div><dt>กรอบโต๊ะขยับตามกล้อง</dt><dd>{TRACKING_TEXT[stream?.roi_tracking] ?? '–'}</dd></div>
          </dl>

          <p className="camera-note">
            กรอบเขียว = ว่าง · เหลือง = กำลังยืนยัน · ส้ม = กำลังจะว่าง · แดง = มีผู้ใช้งาน
          </p>
        </aside>
      </div>
    </section>
  )
}
