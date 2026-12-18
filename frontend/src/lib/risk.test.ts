import { describe, expect, it } from 'vitest'
import { rainLevelIndex, snowLevelIndex, windLevelIndex } from './risk'

// Same edges as backend/trips/tests/test_risk.py
describe('condition bands', () => {
  it.each([
    [24.9, 0], [25, 1], [34.9, 1], [35, 2], [45, 3], [54.9, 3], [55, 4],
  ])('wind %f mph → %i', (v, lvl) => expect(windLevelIndex(v)).toBe(lvl))

  it.each([
    [0.09, 0], [0.1, 1], [0.25, 2], [0.5, 3], [1.0, 3], [1.01, 4],
  ])('rain %f in/hr → %i', (v, lvl) => expect(rainLevelIndex(v)).toBe(lvl))

  it.each([
    [0.4, 0], [0.5, 1], [1.0, 2], [2.0, 3], [3.0, 3], [3.1, 4],
  ])('snow %f in/hr → %i', (v, lvl) => expect(snowLevelIndex(v)).toBe(lvl))
})
