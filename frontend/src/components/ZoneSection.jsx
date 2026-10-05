import CameraPanel from './CameraPanel.jsx'
import DensityChart from './DensityChart.jsx'
import SeatMap from './SeatMap.jsx'
import StatCard from './StatCard.jsx'
import { formatPct } from '../lib/format.js'

/** The selected camera zone (tabs switch zones): summary, seat map, density chart and live camera. */
export default function ZoneSection({ zone, zones, onSelect, connection }) {
  const { site, summary, tables, history, stream, thresholds } = zone

  return (
    <>
      <section className="card" id="zones">
        <header className="card-head">
          <h2 className="card-title">{site.zone} — ที่นั่งและความหนาแน่น</h2>
          {stream?.source && <span className="mono-note">{stream.source}</span>}
        </header>

        <div className="queue-tabs zone-tabs" role="tablist" aria-label="เลือกโซน">
          {zones.map(({ site: s, summary: sum }) => (
            <button
              key={s.id}
              type="button"
              role="tab"
              aria-selected={s.id === site.id}
              className={`queue-tab${s.id === site.id ? ' is-active' : ''}`}
              onClick={() => onSelect(s.id)}
            >
              {s.zone} <span className="tab-note">ว่าง {sum.free_seats} ที่นั่ง</span>
            </button>
          ))}
        </div>

        <div className="stats stats-overview">
          <StatCard label="โต๊ะว่างทั้งโต๊ะ" value={`${summary.empty_tables} / ${summary.total_tables}`} tone="accent" />
          <StatCard label="ที่นั่งว่าง" value={`${summary.free_seats} / ${summary.total_seats}`} tone="accent" />
          <StatCard label="ความหนาแน่นเฉลี่ย" value={formatPct(summary.occupancy_pct)} />
        </div>

        <div className="panels">
          <SeatMap zone={site.zone} tables={tables} mapGrid={site.map_grid} thresholds={thresholds} />
          <DensityChart history={history} />
        </div>
      </section>

      <CameraPanel
        zoneId={site.id}
        zone={site.zone}
        tables={tables}
        stream={stream}
        summary={summary}
        thresholds={thresholds}
        connection={connection}
      />
    </>
  )
}
