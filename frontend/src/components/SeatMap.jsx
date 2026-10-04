import { STATUS_TEXT, stateHint } from '../lib/tables.js'

function gridLayout(tables, mapGrid) {
  const placed = mapGrid && tables.every((t) => t.map)
  if (placed) {
    const [cols, rows] = mapGrid
    return {
      style: { gridTemplateColumns: `repeat(${cols}, 1fr)`, gridTemplateRows: `repeat(${rows}, 1fr)` },
      place: ([col, row, colSpan, rowSpan]) => ({
        gridColumn: `${col} / span ${colSpan}`,
        gridRow: `${row} / span ${rowSpan}`,
      }),
    }
  }
  const cols = Math.min(3, Math.max(1, tables.length))
  return {
    style: { gridTemplateColumns: `repeat(${cols}, 1fr)`, gridAutoRows: '1fr' },
    place: () => undefined,
  }
}

export default function SeatMap({ zone, tables, mapGrid, thresholds }) {
  const { style, place } = gridLayout(tables, mapGrid)

  return (
    <section className="panel">
      <h2 className="panel-title">แผนผังที่นั่ง — {zone}</h2>

      <div className="seat-grid" style={style}>
        {tables.map((table) => {
          const free = table.status === 'Empty'
          const hint = stateHint(table, thresholds)
          return (
            <div
              key={table.id}
              className={`seat${free ? ' is-free' : ''}`}
              style={table.map ? place(table.map) : undefined}
              aria-label={`${table.label}: ${STATUS_TEXT[table.status]}`}
            >
              <div className="seat-head">
                <span className="seat-label">{table.label}</span>
                <span className="seat-name">{table.name}</span>
              </div>
              <div className="seat-foot">
                <span className="seat-status">{STATUS_TEXT[table.status]}</span>
                <span className="seat-meta">{hint ?? (table.seats ? `${table.seats} ที่นั่ง` : '')}</span>
              </div>
            </div>
          )
        })}
      </div>

      <div className="legend">
        <span><i className="swatch swatch-free" />ว่าง</span>
        <span><i className="swatch swatch-busy" />มีผู้ใช้งาน</span>
      </div>
    </section>
  )
}
