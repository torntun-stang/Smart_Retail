import { useState } from 'react'
import LiveBadge from './components/LiveBadge.jsx'
import QueuePanel from './components/QueuePanel.jsx'
import StatCard from './components/StatCard.jsx'
import ZoneSection from './components/ZoneSection.jsx'
import { useLiveStatus } from './lib/useLiveStatus.js'

const ZONE_KEY = 'smartseat.zone'

function savedZone() {
  try {
    return localStorage.getItem(ZONE_KEY)
  } catch {
    return null
  }
}

export default function App() {
  const { status, connection } = useLiveStatus()
  const [activeZone, setActiveZone] = useState(savedZone)
  const zones = status?.zones ?? []
  const queue = status?.queue
  const current = zones.find((z) => z.site.id === activeZone) ?? zones[0]

  const selectZone = (id) => {
    setActiveZone(id)
    try {
      localStorage.setItem(ZONE_KEY, id)
    } catch {
      // storage unavailable: selection just isn't remembered
    }
  }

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
              label={`ที่นั่งว่าง ${site.zone}`}
              value={`${summary.free_seats} / ${summary.total_seats}`}
              tone="accent"
            />
          ))}
          <StatCard label="คนในคิวหน้าร้าน" value={queue ? `${queue.length} คน` : '–'} />
        </div>

        <nav className="zone-nav" aria-label="ไปยังส่วน">
          <a href="#zones">ที่นั่งแต่ละโซน</a>
          <a href="#queue">คิวหน้าร้าน</a>
        </nav>
      </section>

      {current && <ZoneSection zone={current} zones={zones} onSelect={selectZone} connection={connection} />}

      <QueuePanel queue={queue} connection={connection} />
    </main>
  )
}
