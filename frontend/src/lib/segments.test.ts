import { describe, expect, it } from 'vitest'
import type { Checkpoint, LngLat } from '../api/types'
import { haversineMi, positionAt, splitByCheckpoints } from './segments'

const cp = (index: number, segment_miles: number, level: 'low' | 'high' | null): Checkpoint => ({
  index,
  position: [0, 0],
  mile: 0,
  segment_miles,
  eta: '',
  timezone: 'UTC',
  weather: null,
  risk: level ? { level, wind: level, rain: 'low', snow: 'low' } : null,
})

describe('splitByCheckpoints', () => {
  const line: LngLat[] = [[0, 0], [1, 0], [2, 0]]
  const total = haversineMi(line[0], line[2])

  it('tiles the polyline in proportion to segment miles', () => {
    // Provider says 100 mi; the client line is about 138 mi. Boundaries scale.
    const segs = splitByCheckpoints(line, [cp(0, 25, 'low'), cp(1, 50, 'high'), cp(2, 25, null)])
    expect(segs.map((s) => s.level)).toEqual(['low', 'high', null])
    const lens = segs.map((s) => s.path.slice(1).reduce((d, p, i) => d + haversineMi(s.path[i], p), 0))
    expect(lens[0] / total).toBeCloseTo(0.25, 3)
    expect(lens[1] / total).toBeCloseTo(0.5, 3)
    expect(segs[0].path[0]).toEqual([0, 0])
    expect(segs[2].path.at(-1)![0]).toBeCloseTo(2, 6)
    // A segment that spans a vertex keeps that vertex
    expect(segs[1].path).toContainEqual([1, 0])
  })
})

describe('positionAt', () => {
  const mk = (lng: number, eta: string): Checkpoint => ({ ...cp(0, 1, 'low'), position: [lng, 40], eta })
  const cps = [mk(-100, '2026-12-18T12:00:00Z'), mk(-99, '2026-12-18T14:00:00Z')]

  it('interpolates between bracketing checkpoints', () => {
    expect(positionAt(cps, new Date('2026-12-18T13:00:00Z'))).toEqual([-99.5, 40])
  })

  it('is null outside the trip', () => {
    expect(positionAt(cps, new Date('2026-12-18T15:00:00Z'))).toBeNull()
  })
})
