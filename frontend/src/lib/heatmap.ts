import type { HeatmapResponse } from '../api/types'
import { rainLevelIndex, snowLevelIndex, windLevelIndex } from './risk'

export const NO_DATA = 255

export type HeatmapLayer = 'level' | 'wind' | 'rain' | 'snow'

export interface HeatmapGrid {
  start: Date
  hours: number
  cellDeg: number
  cells: [number, number][]
  /** Per layer, the Risk Level index (0–4, or NO_DATA) of [hour * nCells + cell]. */
  levels: Record<HeatmapLayer, Uint8Array>
  /** Raw values for tooltips: wind mph, rain in/hr, snow in/hr. */
  raw: { wind: Uint8Array; rain: Uint8Array; snow: Uint8Array }
}

export function decodeBase64(b64: string): Uint8Array {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

function classify(raw: Uint8Array, toLevel: (v: number) => number, scale: number): Uint8Array {
  const out = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) {
    out[i] = raw[i] === NO_DATA ? NO_DATA : toLevel(raw[i] / scale)
  }
  return out
}

/**
 * Decode once, up front, so moving the slider only indexes into typed arrays.
 * Raw layers are classified here too: rain arrives in 0.01 in/hr steps and
 * snow in 0.1 in/hr steps.
 */
export function decodeHeatmap(res: HeatmapResponse): HeatmapGrid {
  const wind = decodeBase64(res.layers.wind_mph)
  const rain = decodeBase64(res.layers.rain_hundredths_in_hr)
  const snow = decodeBase64(res.layers.snow_tenths_in_hr)
  const expected = res.cells.length * (res.hours + 1)
  for (const a of [wind, rain, snow]) {
    if (a.length !== expected) throw new Error(`heatmap layer has ${a.length} bytes, expected ${expected}`)
  }
  return {
    start: new Date(res.start),
    hours: res.hours,
    cellDeg: res.cell_deg,
    cells: res.cells,
    levels: {
      level: decodeBase64(res.layers.level),
      wind: classify(wind, windLevelIndex, 1),
      rain: classify(rain, rainLevelIndex, 100),
      snow: classify(snow, snowLevelIndex, 10),
    },
    raw: { wind, rain, snow },
  }
}

/** A zero-copy view of one hour of one layer. */
export function frame(grid: HeatmapGrid, layer: HeatmapLayer, hour: number): Uint8Array {
  const n = grid.cells.length
  return grid.levels[layer].subarray(hour * n, (hour + 1) * n)
}

/** The square polygon for a grid cell, given its centre. */
export function cellPolygon([lng, lat]: [number, number], deg: number): [number, number][] {
  const h = deg / 2
  return [
    [lng - h, lat - h],
    [lng + h, lat - h],
    [lng + h, lat + h],
    [lng - h, lat + h],
  ]
}
