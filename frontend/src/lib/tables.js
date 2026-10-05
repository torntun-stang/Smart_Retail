export const STATUS_TEXT = { Empty: 'ว่าง', Occupied: 'มีผู้ใช้งาน' }

/** Short Thai note for tables in the middle of the dwell / clearance debounce, else null. */
export function stateHint(table, thresholds) {
  if (table.state === 'CONFIRMING') {
    return `กำลังยืนยัน ${table.dwell_sec.toFixed(1)} / ${thresholds?.dwell_sec ?? '–'} วิ`
  }
  if (table.state === 'CLEARING') {
    return `กำลังจะว่าง ${table.clearance_sec.toFixed(1)} / ${thresholds?.clear_sec ?? '–'} วิ`
  }
  return null
}

/** 'free' = every seat free, 'partial' = some seats free, 'full' = no seat free. */
export function seatLevel(table) {
  if (!table.seats) return table.status === 'Empty' ? 'free' : 'full'
  if (table.free_seats >= table.seats) return 'free'
  return table.free_seats > 0 ? 'partial' : 'full'
}

export const SEAT_LEVEL_TEXT = { free: 'ว่างทั้งโต๊ะ', partial: 'มีที่ว่างบางส่วน', full: 'เต็ม' }

export function seatText(table) {
  return table.seats ? `ว่าง ${table.free_seats}/${table.seats} ที่นั่ง` : STATUS_TEXT[table.status]
}
