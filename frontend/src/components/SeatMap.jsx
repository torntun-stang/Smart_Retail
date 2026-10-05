import { SEAT_LEVEL_TEXT, seatLevel, seatText, stateHint } from '../lib/tables.js'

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

/** One dot per seat: filled = taken, hollow = free. */
function SeatDots({ table }) {
  if (!table.seats) return null
  return (
    <span className="seat-dots" aria-hidden="true">
      {Array.from({ length: table.seats }, (_, i) => (
        <i key={i} className={i < table.seats_taken ? 'is-taken' : undefined} />
      ))}
    </span>
  )
}

export default function SeatMap({ zone, tables, mapGrid, thresholds }) {
  const { style, place } = gridLayout(tables, mapGrid)

  return (
    <section className="panel">
      <h2 className="panel-title">แผนผังที่นั่ง — {zone}</h2>

      <div className="seat-grid" style={style}>
        {tables.map((table) => {
          const level = seatLevel(table)
          const hint = stateHint(table, thresholds)
          return (
            <div
              key={table.id}
              className={`seat is-${level}`}
              style={table.map ? place(table.map) : undefined}
              aria-label={`โต๊ะ ${table.label}: ${seatText(table)}`}
              title={hint ?? undefined}
            >
              <div className="seat-head">
                <span className="seat-label">{table.label}</span>
                {table.seats && <span className="seat-count">{table.free_seats}/{table.seats}</span>}
              </div>
              <SeatDots table={table} />
            </div>
          )
        })}
      </div>

      <div className="legend">
        {['free', 'partial', 'full'].map((level) => (
          <span key={level}><i className={`swatch swatch-${level}`} />{SEAT_LEVEL_TEXT[level]}</span>
        ))}
        <span><i className="seat-dot-legend" />= ที่นั่งว่าง</span>
      </div>
    </section>
  )
}
