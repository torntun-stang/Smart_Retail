import LiveBadge from './components/LiveBadge.jsx'
import QueuePanel from './components/QueuePanel.jsx'
import StatCard from './components/StatCard.jsx'
import ZoneSection from './components/ZoneSection.jsx'
import { useLiveStatus } from './lib/useLiveStatus.js'

export default function App() {
  const { status, connection } = useLiveStatus()
  const zones = status?.zones ?? []
  const queue = status?.queue

  return (
    <main className="page">
      <section className="card">
        <header className="card-head">
          <h1 className="card-title">
            SmartSeat AI · {status?.site?.name ?? 'Smart Retail'} — ภาพรวม
          </h1>
          <LiveBadge connection={connection} updatedAt={status?.updated_at} />
        </header>

        <div className="stats stats-overview">
          {zones.map(({ site, summary }) => (
            <StatCard
              key={site.id}
              label={`โต๊ะว่าง ${site.zone}`}
              value={`${summary.empty_tables} / ${summary.total_tables}`}
              tone="accent"
            />
          ))}
          <StatCard label="คนในคิวหน้าร้าน" value={queue ? `${queue.length} คน` : '–'} />
        </div>

        {zones.length > 0 && (
          <nav className="zone-nav" aria-label="ไปยังส่วน">
            {zones.map(({ site }) => (
              <a key={site.id} href={`#zone-${site.id}`}>{site.zone}</a>
            ))}
            <a href="#queue">คิวหน้าร้าน</a>
          </nav>
        )}
      </section>

      {zones.map((zone) => (
        <ZoneSection key={zone.site.id} zone={zone} connection={connection} />
      ))}

      <QueuePanel queue={queue} connection={connection} />
    </main>
  )
}
