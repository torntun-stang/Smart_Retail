import CameraPanel from './components/CameraPanel.jsx'
import DensityChart from './components/DensityChart.jsx'
import LiveBadge from './components/LiveBadge.jsx'
import QueuePanel from './components/QueuePanel.jsx'
import SeatMap from './components/SeatMap.jsx'
import StatCard from './components/StatCard.jsx'
import { formatPct } from './lib/format.js'
import { useLiveStatus } from './lib/useLiveStatus.js'

export default function App() {
  const { status, connection } = useLiveStatus()
  const site = status?.site
  const summary = status?.summary
  const tables = status?.tables ?? []
  const zone = site?.zone ?? 'โซน A'

  return (
    <main className="page">
      <section className="card">
        <header className="card-head">
          <h1 className="card-title">
            SmartSeat AI · {site?.name ?? 'Smart Retail'} — Zone Occupancy
          </h1>
          <LiveBadge connection={connection} updatedAt={status?.updated_at} />
        </header>

        <div className="stats">
          <StatCard
            label="โต๊ะว่าง"
            value={summary ? `${summary.empty_tables} / ${summary.total_tables}` : '– / –'}
            tone="accent"
          />
          <StatCard
            label="ความหนาแน่นเฉลี่ย"
            value={summary ? formatPct(summary.occupancy_pct) : '–'}
            tone="accent"
          />
        </div>

        <div className="panels">
          <SeatMap zone={zone} tables={tables} mapGrid={site?.map_grid} thresholds={status?.thresholds} />
          <DensityChart history={status?.history} />
        </div>
      </section>

      <CameraPanel
        zone={zone}
        tables={tables}
        stream={status?.stream}
        summary={summary}
        thresholds={status?.thresholds}
        connection={connection}
      />

      <QueuePanel queue={status?.queue} connection={connection} />
    </main>
  )
}
