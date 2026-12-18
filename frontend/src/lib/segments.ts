import type { Checkpoint, LngLat, RiskLevel } from '../api/types'

const R_MI = 3958.8
const rad = (d: number) => (d * Math.PI) / 180

export function haversineMi(a: LngLat, b: LngLat): number {
  const dLat = rad(b[1] - a[1])
  const dLng = rad(b[0] - a[0])
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a[1])) * Math.cos(rad(b[1])) * Math.sin(dLng / 2) ** 2
  return 2 * R_MI * Math.asin(Math.sqrt(Math.min(1, h)))
}

export interface ColoredSegment {
  path: LngLat[]
  level: RiskLevel | null
  checkpoint: number
}

/**
 * Cut a route polyline into its Checkpoint Segments, so the route can be
 * coloured by Checkpoint Risk. The client's polyline is simplified, so its
 * length differs slightly from the provider's. Segment boundaries are
 * therefore placed proportionally along the line.
 */
export function splitByCheckpoints(polyline: LngLat[], checkpoints: Checkpoint[]): ColoredSegment[] {
  if (polyline.length < 2 || checkpoints.length === 0) return []
  const cum = [0]
  for (let i = 1; i < polyline.length; i++) cum.push(cum[i - 1] + haversineMi(polyline[i - 1], polyline[i]))
  const lineTotal = cum[cum.length - 1]
  const routeTotal = checkpoints.reduce((s, c) => s + c.segment_miles, 0)
  const scale = routeTotal > 0 ? lineTotal / routeTotal : 0

  const pointAt = (d: number): [LngLat, number] => {
    // Returns the interpolated point and the index of the vertex before it.
    let i = 0
    while (i < cum.length - 2 && cum[i + 1] < d) i++
    const span = cum[i + 1] - cum[i]
    const t = span > 0 ? Math.min(1, Math.max(0, (d - cum[i]) / span)) : 0
    const [a, b] = [polyline[i], polyline[i + 1]]
    return [[a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], i]
  }

  const out: ColoredSegment[] = []
  let start = 0
  for (const cp of checkpoints) {
    const end = Math.min(lineTotal, start + cp.segment_miles * scale)
    const [p0, i0] = pointAt(start)
    const [p1, i1] = pointAt(end)
    const path: LngLat[] = [p0, ...polyline.slice(i0 + 1, i1 + 1), p1]
    out.push({ path, level: cp.risk?.level ?? null, checkpoint: cp.index })
    start = end
  }
  return out
}

/**
 * Where the truck is at a given time: interpolated between the Checkpoints
 * whose ETAs bracket it. Null before departure or after arrival.
 */
export function positionAt(checkpoints: Checkpoint[], when: Date): LngLat | null {
  const t = when.getTime()
  for (let i = 1; i < checkpoints.length; i++) {
    const a = checkpoints[i - 1]
    const b = checkpoints[i]
    const ta = Date.parse(a.eta)
    const tb = Date.parse(b.eta)
    if (t >= ta && t <= tb) {
      const f = tb > ta ? (t - ta) / (tb - ta) : 0
      return [a.position[0] + (b.position[0] - a.position[0]) * f, a.position[1] + (b.position[1] - a.position[1]) * f]
    }
  }
  return null
}
