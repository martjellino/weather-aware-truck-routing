export function formatDuration(seconds: number): string {
  const m = Math.round(seconds / 60)
  const h = Math.floor(m / 60)
  return h > 0 ? `${h} h ${String(m % 60).padStart(2, '0')} min` : `${m} min`
}

export function formatMiles(mi: number, digits = 0): string {
  return `${mi.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits })} mi`
}

/** Wall-clock time in a given IANA zone, with the zone's short name. */
export function formatInZone(iso: string | Date, timeZone: string, withDate = true): string {
  return new Intl.DateTimeFormat('en-US', {
    timeZone,
    weekday: withDate ? 'short' : undefined,
    month: withDate ? 'short' : undefined,
    day: withDate ? 'numeric' : undefined,
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  }).format(typeof iso === 'string' ? new Date(iso) : iso)
}

/** Value for <input type="datetime-local">: now + offset, rounded up to the hour, browser-local. */
export function defaultDepartureLocal(offsetHours = 1): string {
  const d = new Date()
  d.setMinutes(0, 0, 0)
  d.setHours(d.getHours() + offsetHours)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
