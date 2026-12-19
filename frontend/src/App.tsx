import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api/client'
import type { TripPlan, TripRequest } from './api/types'
import { ForecastControls } from './components/ForecastControls'
import { MapView } from './components/MapView'
import { RouteCards } from './components/RouteCards'
import { TripForm } from './components/TripForm'
import { decodeHeatmap, type HeatmapGrid, type HeatmapLayer } from './lib/heatmap'

type HeatmapStatus = 'idle' | 'loading' | 'ready' | 'error'

export default function App() {
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [selected, setSelected] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [heatmap, setHeatmap] = useState<HeatmapGrid | null>(null)
  const [heatmapStatus, setHeatmapStatus] = useState<HeatmapStatus>('idle')
  const [heatmapVisible, setHeatmapVisible] = useState(true)
  const [layer, setLayer] = useState<HeatmapLayer>('level')
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)

  const inflight = useRef<AbortController | null>(null)

  // The API may be asleep on free hosting (about a minute to wake). Ping it on
  // load so it wakes while the driver fills in the form, and say so if it's slow.
  const [serverWaking, setServerWaking] = useState(false)
  useEffect(() => {
    let done = false
    const slow = window.setTimeout(() => !done && setServerWaking(true), 2500)
    const ping = (attempt: number): void => {
      api
        .health()
        .then(() => {
          done = true
          setServerWaking(false)
        })
        .catch(() => {
          if (attempt < 6) window.setTimeout(() => ping(attempt + 1), 10_000)
        })
    }
    ping(0)
    return () => window.clearTimeout(slow)
  }, [])

  const submit = useCallback(async (req: TripRequest) => {
    inflight.current?.abort()
    const ctrl = new AbortController()
    inflight.current = ctrl
    setLoading(true)
    setError(null)
    setPlaying(false)
    setHeatmap(null)
    setHeatmapStatus('idle')
    try {
      const p = await api.planTrip(req, ctrl.signal)
      setPlan(p)
      setSelected(p.recommended)
      setHour(0)
      setLoading(false)

      // Routes are on screen. The heatmap (the largest payload) follows.
      setHeatmapStatus('loading')
      const hm = await api.heatmap(p.trip_id, ctrl.signal)
      setHeatmap(decodeHeatmap(hm))
      setHeatmapStatus('ready')
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
      if (ctrl.signal.aborted) return
      setLoading(false)
      setHeatmapStatus((s) => (s === 'loading' ? 'error' : s))
      setError((e as Error).message)
    }
  }, [])

  const selectedRoute = plan?.routes[selected]

  return (
    <div className="app">
      <aside className="sidebar">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          <p className="muted">Compare three routes by the weather your truck will meet at each checkpoint.</p>
        </header>
        {serverWaking && (
          <div className="alert warn" role="status">
            Waking up the server (free hosting). The first request can take up to a minute.
          </div>
        )}
        <TripForm loading={loading} onSubmit={submit} />
        {error && (
          <div className="alert error" role="alert">
            {error}
          </div>
        )}
        {plan?.warnings.map((w) => (
          <div key={w} className={`alert ${w.startsWith('No safe route') ? 'danger' : 'warn'}`} role="status">
            {w}
          </div>
        ))}
        {plan && <RouteCards plan={plan} selected={selected} onSelect={setSelected} />}
        <footer className="muted">
          Routing © Mapbox · Weather © Open-Meteo · Map © CARTO, OpenStreetMap contributors. Routes are car-profile, not
          truck-legal routing.
        </footer>
      </aside>
      <main className="map-area">
        <MapView
          plan={plan}
          selected={selected}
          onSelect={setSelected}
          heatmap={heatmap}
          heatmapVisible={heatmapVisible}
          layer={layer}
          hour={hour}
        />
        {plan && (
          <ForecastControls
            hour={hour}
            maxHour={heatmap?.hours ?? 48}
            onHour={setHour}
            playing={playing}
            onPlaying={setPlaying}
            layer={layer}
            onLayer={setLayer}
            visible={heatmapVisible}
            onVisible={setHeatmapVisible}
            start={heatmap?.start ?? new Date(plan.departure)}
            timeZone={plan.origin_timezone}
            tripHours={selectedRoute ? selectedRoute.duration_seconds / 3600 : 0}
            status={heatmapStatus}
            loadLb={plan.load_lb}
          />
        )}
        {loading && <div className="map-loading">Fetching routes and forecasts…</div>}
      </main>
    </div>
  )
}
