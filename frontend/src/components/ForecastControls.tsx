import { useEffect } from 'react'
import { formatInZone } from '../lib/format'
import type { HeatmapLayer } from '../lib/heatmap'
import { LEVELS, LEVEL_LABEL, levelColor } from '../lib/risk'

const LAYERS: { id: HeatmapLayer; label: string }[] = [
  { id: 'level', label: 'Risk' },
  { id: 'wind', label: 'Wind' },
  { id: 'rain', label: 'Rain' },
  { id: 'snow', label: 'Snow' },
]

const PLAY_MS_PER_HOUR = 400

interface Props {
  hour: number
  maxHour: number
  onHour: (h: number | ((h: number) => number)) => void
  playing: boolean
  onPlaying: (p: boolean) => void
  layer: HeatmapLayer
  onLayer: (l: HeatmapLayer) => void
  visible: boolean
  onVisible: (v: boolean) => void
  start: Date | null
  timeZone: string
  tripHours: number // duration of the selected route, shown on the track
  status: 'idle' | 'loading' | 'ready' | 'error'
  loadLb: number
}

export function ForecastControls(p: Props) {
  const { playing, onHour, onPlaying, maxHour } = p

  useEffect(() => {
    if (!playing) return
    const t = window.setInterval(() => onHour((h) => (h >= maxHour ? 0 : h + 1)), PLAY_MS_PER_HOUR)
    return () => window.clearInterval(t)
  }, [playing, onHour, maxHour])

  const disabled = p.status !== 'ready'
  const when = p.start ? new Date(p.start.getTime() + p.hour * 3600_000) : null
  const tripPct = Math.min(100, (p.tripHours / maxHour) * 100)

  return (
    <div className="forecast-controls" aria-label="Weather heatmap controls">
      <div className="fc-row">
        <button
          type="button"
          className="icon"
          onClick={() => onPlaying(!playing)}
          disabled={disabled}
          aria-label={playing ? 'Pause' : 'Play forecast'}
        >
          {playing ? '❚❚' : '▶'}
        </button>
        <div className="slider-wrap">
          <div className="trip-span" style={{ width: `${tripPct}%` }} title="Selected route's travel window" />
          <input
            type="range"
            min={0}
            max={maxHour}
            step={1}
            value={p.hour}
            disabled={disabled}
            onChange={(e) => {
              onPlaying(false)
              onHour(Number(e.target.value))
            }}
            aria-label="Forecast hour after departure"
          />
        </div>
        <div className="fc-time">
          <strong>+{p.hour} h</strong>
          <span>{when ? formatInZone(when, p.timeZone) : '—'}</span>
        </div>
      </div>
      <div className="fc-row">
        <label className="toggle">
          <input type="checkbox" checked={p.visible} onChange={(e) => p.onVisible(e.target.checked)} />
          Heatmap
        </label>
        <div className="segmented" role="radiogroup" aria-label="Heatmap layer">
          {LAYERS.map((l) => (
            <button
              key={l.id}
              type="button"
              role="radio"
              aria-checked={p.layer === l.id}
              className={p.layer === l.id ? 'on' : undefined}
              onClick={() => p.onLayer(l.id)}
            >
              {l.label}
            </button>
          ))}
        </div>
        <div className="legend">
          {LEVELS.map((l) => (
            <span key={l}>
              <i style={{ background: levelColor(l) }} />
              {LEVEL_LABEL[l]}
            </span>
          ))}
        </div>
        {p.status === 'loading' && <span className="muted">Loading forecast grid…</span>}
        {p.status === 'error' && <span className="field-error">Heatmap unavailable</span>}
      </div>
      {/* Always rendered, so switching layers never shifts the controls. */}
      <small className="muted fc-note">
        {p.layer === 'level'
          ? `Checkpoint risk at each hour, including load rules for ${p.loadLb.toLocaleString('en-US')} lb.`
          : `${p.layer === 'wind' ? 'Sustained wind, before load rules.' : 'Hourly rate.'} Coloured with the same thresholds as the risk table.`}
      </small>
    </div>
  )
}
