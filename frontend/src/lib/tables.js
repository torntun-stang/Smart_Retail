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
