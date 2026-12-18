import type { RiskLevel } from '../api/types'

export const LEVELS: RiskLevel[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

export const LEVEL_LABEL: Record<RiskLevel, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
}

export type RGB = [number, number, number]

// Ordered sequential ramp, green → dark purple. The two ends stay
// distinguishable under common colour-vision deficiencies.
export const LEVEL_RGB: Record<RiskLevel, RGB> = {
  low: [46, 158, 92],
  moderate: [240, 196, 40],
  high: [240, 128, 32],
  severe: [214, 39, 40],
  no_travel: [100, 24, 110],
}

export const NO_DATA_RGB: RGB = [150, 150, 150]

export const rgb = (c: RGB) => `rgb(${c[0]}, ${c[1]}, ${c[2]})`

export const levelColor = (level: RiskLevel | null | undefined) =>
  rgb(level ? LEVEL_RGB[level] : NO_DATA_RGB)

export const levelFromIndex = (i: number): RiskLevel | null => LEVELS[i] ?? null

// Condition thresholds (lower bound of each band from Moderate up). They mirror
// backend/trips/domain/risk.py and colour the raw-weather heatmap layers.
// Wind is shown before Load Rules.
const BANDS = {
  wind: [25, 35, 45, 55], // mph, band includes its lower bound
  rain: [0.1, 0.25, 0.5], // in/hr; No Travel is strictly > 1.00
  snow: [0.5, 1.0, 2.0], // in/hr; No Travel is strictly > 3.0
} as const

export function windLevelIndex(mph: number): number {
  return BANDS.wind.filter((t) => mph >= t).length
}

export function rainLevelIndex(inHr: number): number {
  return inHr > 1.0 ? 4 : BANDS.rain.filter((t) => inHr >= t).length
}

export function snowLevelIndex(inHr: number): number {
  return inHr > 3.0 ? 4 : BANDS.snow.filter((t) => inHr >= t).length
}
