import type { PickingInfo } from '@deck.gl/core'
import { PathLayer, ScatterplotLayer, SolidPolygonLayer } from '@deck.gl/layers'
import { MapboxOverlay, type MapboxOverlayProps } from '@deck.gl/mapbox'
import 'maplibre-gl/dist/maplibre-gl.css'
import { useEffect, useMemo, useRef } from 'react'
import { Map, NavigationControl, useControl, type MapRef } from 'react-map-gl/maplibre'
import type { Checkpoint, LngLat, RouteOption, TripPlan } from '../api/types'
import { formatInZone } from '../lib/format'
import { NO_DATA, cellPolygon, frame, type HeatmapGrid, type HeatmapLayer } from '../lib/heatmap'
import { LEVEL_LABEL, LEVEL_RGB, NO_DATA_RGB, levelFromIndex, type RGB } from '../lib/risk'
import { positionAt, splitByCheckpoints, type ColoredSegment } from '../lib/segments'

// Free, keyless vector basemap (CARTO Positron). A light basemap keeps the risk colours readable.
const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json'
const INITIAL_VIEW = { longitude: -96, latitude: 38.5, zoom: 3.6 }
const HEATMAP_ALPHA = 120

function DeckGLOverlay(props: MapboxOverlayProps) {
  const overlay = useControl<MapboxOverlay>(() => new MapboxOverlay(props))
  overlay.setProps(props)
  return null
}

const levelRgb = (cp: { risk: Checkpoint['risk'] }): RGB => (cp.risk ? LEVEL_RGB[cp.risk.level] : NO_DATA_RGB)

interface Props {
  plan: TripPlan | null
  selected: number
  onSelect: (index: number) => void
  heatmap: HeatmapGrid | null
  heatmapVisible: boolean
  layer: HeatmapLayer
  hour: number
}

interface SegmentDatum extends ColoredSegment {
  route: number
}
interface CheckpointDatum extends Checkpoint {
  route: number
}

function checkpointTooltip(c: CheckpointDatum, plan: TripPlan): string {
  const r = plan.routes[c.route]
  const w = c.weather
  const level = c.risk ? LEVEL_LABEL[c.risk.level] : 'No forecast'
  const conditions = w
    ? `<div>Wind ${w.wind_mph.toFixed(0)} mph <span class="muted">(gust ${w.gust_mph.toFixed(0)})</span> · ${
        c.risk ? LEVEL_LABEL[c.risk.wind] : ''
      }</div>
       <div>Rain ${w.rain_in_hr.toFixed(2)} in/hr · ${c.risk ? LEVEL_LABEL[c.risk.rain] : ''}</div>
       <div>Snow ${w.snow_in_hr.toFixed(2)} in/hr · ${c.risk ? LEVEL_LABEL[c.risk.snow] : ''}</div>`
    : '<div class="muted">Outside the forecast horizon</div>'
  return `<div class="tt">
    <div class="tt-title">#${r.rank} ${r.summary || `Route ${r.index + 1}`} · checkpoint ${c.index + 1}</div>
    <div><b>${level}</b> · mile ${c.mile.toFixed(0)}</div>
    <div>ETA ${formatInZone(c.eta, c.timezone)}</div>
    ${conditions}
  </div>`
}

export function MapView({ plan, selected, onSelect, heatmap, heatmapVisible, layer, hour }: Props) {
  const mapRef = useRef<MapRef>(null)

  // Fit the view to the routes whenever a new plan arrives.
  useEffect(() => {
    if (!plan || !mapRef.current) return
    let [minX, minY, maxX, maxY] = [180, 90, -180, -90]
    for (const r of plan.routes)
      for (const [x, y] of r.polyline) {
        minX = Math.min(minX, x)
        minY = Math.min(minY, y)
        maxX = Math.max(maxX, x)
        maxY = Math.max(maxY, y)
      }
    mapRef.current.fitBounds(
      [
        [minX, minY],
        [maxX, maxY],
      ],
      { padding: { top: 60, bottom: 160, left: 60, right: 60 }, duration: 800 },
    )
  }, [plan])

  // Static per plan. Computed once, not per slider tick.
  const segments = useMemo<SegmentDatum[]>(
    () =>
      plan?.routes.flatMap((r: RouteOption) =>
        splitByCheckpoints(r.polyline, r.checkpoints).map((s) => ({ ...s, route: r.index })),
      ) ?? [],
    [plan],
  )
  const checkpoints = useMemo<CheckpointDatum[]>(
    () => plan?.routes.flatMap((r) => r.checkpoints.map((c) => ({ ...c, route: r.index }))) ?? [],
    [plan],
  )
  const cellPolys = useMemo(
    () => heatmap?.cells.map((c) => cellPolygon(c, heatmap.cellDeg)) ?? [],
    [heatmap],
  )
  const cellIndices = useMemo(() => Array.from(cellPolys, (_, i) => i), [cellPolys])
  const currentFrame = useMemo(
    () => (heatmap ? frame(heatmap, layer, hour) : null),
    [heatmap, layer, hour],
  )
  const truck = useMemo<LngLat | null>(() => {
    if (!plan || !heatmap) return null
    const r = plan.routes[selected]
    return r ? positionAt(r.checkpoints, new Date(heatmap.start.getTime() + hour * 3600_000)) : null
  }, [plan, heatmap, selected, hour])

  // Draw unselected routes first so the selected one sits on top. Depends on
  // selection only, so moving the slider doesn't re-sort.
  const [sortedSegments, sortedCheckpoints] = useMemo(() => {
    const order = (d: { route: number }) => (d.route === selected ? 1 : 0)
    return [
      [...segments].sort((a, b) => order(a) - order(b)),
      [...checkpoints].sort((a, b) => order(a) - order(b)),
    ] as const
  }, [segments, checkpoints, selected])

  const layers = useMemo(() => {
    if (!plan) return []
    const origin = plan.routes[0]?.polyline[0]
    const destination = plan.routes[0]?.polyline.at(-1)

    return [
      new SolidPolygonLayer<number>({
        id: 'heatmap',
        data: cellIndices,
        visible: heatmapVisible && !!currentFrame,
        getPolygon: (i) => cellPolys[i],
        getFillColor: (i) => {
          const v = currentFrame ? currentFrame[i] : NO_DATA
          if (v === NO_DATA) return [0, 0, 0, 0]
          const lvl = levelFromIndex(v)
          return lvl ? [...LEVEL_RGB[lvl], lvl === 'low' ? 40 : HEATMAP_ALPHA] : [0, 0, 0, 0]
        },
        // Only colours change per hour. Geometry is uploaded once, and the GPU
        // eases between frames.
        updateTriggers: { getFillColor: [currentFrame] },
        transitions: { getFillColor: 250 },
        pickable: true,
      }),
      new PathLayer<SegmentDatum>({
        id: 'route-casing',
        data: sortedSegments,
        getPath: (d) => d.path,
        getColor: (d) => (d.route === selected ? [30, 30, 30, 230] : [255, 255, 255, 200]),
        getWidth: (d) => (d.route === selected ? 10 : 7),
        widthUnits: 'pixels',
        capRounded: true,
        jointRounded: true,
        updateTriggers: { getColor: selected, getWidth: selected },
      }),
      new PathLayer<SegmentDatum>({
        id: 'route-risk',
        data: sortedSegments,
        getPath: (d) => d.path,
        getColor: (d) => [...(d.level ? LEVEL_RGB[d.level] : NO_DATA_RGB), d.route === selected ? 255 : 110],
        getWidth: (d) => (d.route === selected ? 6 : 4),
        widthUnits: 'pixels',
        capRounded: true,
        jointRounded: true,
        pickable: true,
        updateTriggers: { getColor: selected, getWidth: selected },
      }),
      new ScatterplotLayer<CheckpointDatum>({
        id: 'checkpoints',
        data: sortedCheckpoints,
        getPosition: (d) => d.position,
        getFillColor: (d) => [...levelRgb(d), d.route === selected ? 255 : 140],
        getLineColor: (d) => (d.route === selected ? [20, 20, 20, 255] : [255, 255, 255, 200]),
        getRadius: (d) => (d.route === selected ? 6 : 3.5),
        radiusUnits: 'pixels',
        lineWidthMinPixels: 1.5,
        stroked: true,
        pickable: true,
        updateTriggers: { getFillColor: selected, getLineColor: selected, getRadius: selected },
      }),
      new ScatterplotLayer<{ p: LngLat; kind: 'origin' | 'destination' | 'truck' }>({
        id: 'markers',
        data: [
          ...(origin ? [{ p: origin, kind: 'origin' as const }] : []),
          ...(destination ? [{ p: destination, kind: 'destination' as const }] : []),
          ...(truck ? [{ p: truck, kind: 'truck' as const }] : []),
        ],
        getPosition: (d) => d.p,
        getFillColor: (d) =>
          d.kind === 'truck' ? [37, 99, 235, 255] : d.kind === 'origin' ? [255, 255, 255, 255] : [20, 20, 20, 255],
        getLineColor: (d) => (d.kind === 'origin' ? [20, 20, 20, 255] : [255, 255, 255, 255]),
        getRadius: (d) => (d.kind === 'truck' ? 9 : 8),
        radiusUnits: 'pixels',
        lineWidthMinPixels: 3,
        stroked: true,
      }),
    ]
  }, [plan, sortedSegments, sortedCheckpoints, selected, cellIndices, cellPolys, currentFrame, heatmapVisible, truck])

  const getTooltip = (info: PickingInfo) => {
    if (!info.object || !plan) return null
    if (info.layer?.id === 'checkpoints') return { html: checkpointTooltip(info.object as CheckpointDatum, plan) }
    if (info.layer?.id === 'route-risk') {
      const s = info.object as SegmentDatum
      const cp = plan.routes[s.route].checkpoints[s.checkpoint]
      return cp ? { html: checkpointTooltip({ ...cp, route: s.route }, plan) } : null
    }
    if (info.layer?.id === 'heatmap' && heatmap && currentFrame) {
      const i = info.object as number
      const n = heatmap.cells.length
      const k = hour * n + i
      const lvl = levelFromIndex(currentFrame[i])
      if (heatmap.raw.wind[k] === NO_DATA) return null
      return {
        html: `<div class="tt"><b>${lvl ? LEVEL_LABEL[lvl] : 'No data'}</b> (${layer === 'level' ? 'risk with load' : layer})
          <div>Wind ${heatmap.raw.wind[k]} mph · Rain ${(heatmap.raw.rain[k] / 100).toFixed(2)} in/hr · Snow ${(
            heatmap.raw.snow[k] / 10
          ).toFixed(1)} in/hr</div></div>`,
      }
    }
    return null
  }

  return (
    <Map ref={mapRef} initialViewState={INITIAL_VIEW} mapStyle={MAP_STYLE} style={{ width: '100%', height: '100%' }}>
      <NavigationControl position="top-right" showCompass={false} />
      <DeckGLOverlay
        layers={layers}
        getTooltip={getTooltip}
        onClick={(info) => {
          const obj = info.object as { route?: number } | undefined
          if (obj && typeof obj.route === 'number') onSelect(obj.route)
        }}
        getCursor={({ isHovering }) => (isHovering ? 'pointer' : 'grab')}
      />
    </Map>
  )
}
