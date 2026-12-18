// Mirrors backend/trips/serializers.py. Positions are [lng, lat].

export type RiskLevel = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'
export type LngLat = [number, number]

export interface Place {
  name: string
  lat: number
  lng: number
}

export interface TripRequest {
  origin: Place
  destination: Place
  departure_local: string // origin wall-clock, "YYYY-MM-DDTHH:mm"
  load_lb: number
  interval_mi: 10 | 25 | 50
}

export interface CheckpointWeather {
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
}

export interface CheckpointRisk {
  level: RiskLevel
  wind: RiskLevel
  rain: RiskLevel
  snow: RiskLevel
}

export interface Checkpoint {
  index: number
  position: LngLat
  mile: number
  segment_miles: number
  eta: string // ISO, UTC
  timezone: string
  weather: CheckpointWeather | null
  risk: CheckpointRisk | null
}

export interface RouteOption {
  index: number
  rank: number
  summary: string
  is_detour: boolean
  distance_miles: number
  duration_seconds: number
  risk_miles: Record<RiskLevel, number>
  no_data_miles: number
  average_risk: number | null
  worst_level: RiskLevel | null
  polyline: LngLat[]
  checkpoints: Checkpoint[]
}

export interface TripPlan {
  trip_id: string
  departure: string
  origin_timezone: string
  load_lb: number
  interval_mi: number
  recommended: number
  no_safe_route: boolean
  warnings: string[]
  routes: RouteOption[]
}

export interface HeatmapResponse {
  start: string
  hours: number
  cell_deg: number
  cells: LngLat[]
  layers: {
    level: string
    wind_mph: string
    rain_hundredths_in_hr: string
    snow_tenths_in_hr: string
  }
}
