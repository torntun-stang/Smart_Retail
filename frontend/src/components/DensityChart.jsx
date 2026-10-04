import { formatClock, formatDuration, formatPct } from '../lib/format.js'

// Bar color by density level, matching the design: peak = red, busy = black, normal = gray
const LEVELS = [
  { min: 75, className: 'lvl-high', label: 'หนาแน่นมาก ≥75%' },
  { min: 50, className: 'lvl-mid', label: 'ปานกลาง 50–74%' },
  { min: 0, className: 'lvl-low', label: 'เบาบาง <50%' },
]
const levelOf = (pct) => LEVELS.find((l) => pct >= l.min)

export default function DensityChart({ history }) {
  const points = history?.points ?? []
  const bucketSec = history?.bucket_sec ?? 60
  const withSeconds = bucketSec < 60
  const hasData = points.some((p) => p.occupancy_pct !== null)
  const ticks = points.length
    ? [points[0], points[Math.floor((points.length - 1) / 2)], points[points.length - 1]]
    : []

  return (
    <section className="panel">
      <div className="panel-head">
        <h2 className="panel-title">ความหนาแน่นตามช่วงเวลา</h2>
        <span className="panel-note">เฉลี่ยทุก {formatDuration(bucketSec)}</span>
      </div>

      <div className="chart" role="list" aria-label="ความหนาแน่นตามช่วงเวลา">
        {!hasData && <div className="chart-empty">กำลังเก็บข้อมูล…</div>}
        {points.map((point, i) => {
          const pct = point.occupancy_pct
          const time = formatClock(point.start, { seconds: withSeconds })
          const isCurrent = i === points.length - 1
          const tip = pct === null ? `${time} · ไม่มีข้อมูล` : `${time} · ${formatPct(pct)}${isCurrent ? ' (ล่าสุด)' : ''}`
          const edge = i === 0 ? ' is-first' : isCurrent ? ' is-last' : ''
          return (
            <div key={point.start} className={`bar-slot${edge}`} role="listitem" tabIndex={0} aria-label={tip}>
              {pct !== null && (
                <div className={`bar ${levelOf(pct).className}`} style={{ height: `max(${pct}%, 3px)` }} />
              )}
              <span className="bar-tip" style={{ bottom: `calc(${pct ?? 0}% + 10px)` }}>{tip}</span>
            </div>
          )
        })}
      </div>

      <div className="axis">
        {ticks.map((p, i) => (
          <span key={i}>{formatClock(p.start, { seconds: withSeconds })}</span>
        ))}
      </div>

      <div className="legend">
        {LEVELS.map((l) => (
          <span key={l.className}><i className={`swatch ${l.className}`} />{l.label}</span>
        ))}
      </div>
    </section>
  )
}
