import CameraPanel from './CameraPanel.jsx'
import DensityChart from './DensityChart.jsx'
import SeatMap from './SeatMap.jsx'
import StatCard from './StatCard.jsx'
import { formatPct } from '../lib/format.js'

/** One camera zone: summary, seat map, density chart and the live camera. */
export default function ZoneSection({ zone, connection }) {
  const { site, summary, tables, history, stream, thresholds } = zone

  return (
    <>
      <section className="card" id={`zone-${site.id}`}>
        <header className="card-head">
          <h2 className="card-title">{site.zone} — ความหนาแน่นโต๊ะ</h2>
          {stream?.source && <span className="mono-note">{stream.source}</span>}
        </header>

        <div className="stats">
          <StatCard label="โต๊ะว่าง" value={`${summary.empty_tables} / ${summary.total_tables}`} tone="accent" />
          <StatCard label="ความหนาแน่นเฉลี่ย" value={formatPct(summary.occupancy_pct)} tone="accent" />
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
