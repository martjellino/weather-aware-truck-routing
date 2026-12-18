import { describe, expect, it } from 'vitest'
import type { HeatmapResponse } from '../api/types'
import { NO_DATA, decodeHeatmap, frame } from './heatmap'

const b64 = (bytes: number[]) => btoa(String.fromCharCode(...bytes))

// 2 cells × 2 frames (hours = 1), hour-major
const res: HeatmapResponse = {
  start: '2026-12-18T12:00:00+00:00',
  hours: 1,
  cell_deg: 0.25,
  cells: [[-100, 40], [-99.75, 40]],
  layers: {
    level: b64([0, 4, 2, NO_DATA]),
    wind_mph: b64([10, 60, 40, NO_DATA]),
    rain_hundredths_in_hr: b64([0, 10, 25, NO_DATA]),
    snow_tenths_in_hr: b64([0, 5, 31, NO_DATA]),
  },
}

describe('decodeHeatmap', () => {
  const grid = decodeHeatmap(res)

  it('slices frames hour-major', () => {
    expect([...frame(grid, 'level', 0)]).toEqual([0, 4])
    expect([...frame(grid, 'level', 1)]).toEqual([2, NO_DATA])
  })

  it('classifies raw layers with their scale and keeps no-data', () => {
    expect([...frame(grid, 'wind', 0)]).toEqual([0, 4])
    expect([...frame(grid, 'rain', 1)]).toEqual([2, NO_DATA]) // 0.25 in/hr → High
    expect([...frame(grid, 'snow', 1)]).toEqual([4, NO_DATA]) // 3.1 in/hr → No Travel
    expect([...frame(grid, 'snow', 0)]).toEqual([0, 1]) // 0.5 in/hr → Moderate
  })

  it('rejects truncated layers', () => {
    expect(() => decodeHeatmap({ ...res, layers: { ...res.layers, wind_mph: b64([1]) } })).toThrow()
  })
})
