import type { HeatmapResponse, Place, TripPlan, TripRequest } from './types'

// Empty in dev (Vite proxies /api). In production, the backend's origin.
const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {}

function describe(body: unknown): string {
  if (body && typeof body === 'object') {
    const b = body as Record<string, unknown>
    if (typeof b.detail === 'string') return b.detail
    // DRF validation errors: { field: ["msg"] } or { non_field_errors: [...] }
    return Object.entries(b)
      .map(([k, v]) => {
        const msg = Array.isArray(v) ? v.join(' ') : typeof v === 'object' ? describe(v) : String(v)
        return k === 'non_field_errors' ? msg : `${k.replace(/_/g, ' ')}: ${msg}`
      })
      .join(' · ')
  }
  return 'Unexpected error'
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError('Cannot reach the server.')
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 429) throw new ApiError('Too many requests. Wait a moment and retry.')
    throw new ApiError(describe(body))
  }
  return body as T
}

export const api = {
  health: (signal?: AbortSignal) => request<{ ok: boolean }>('/api/health', { signal }),
  planTrip: (req: TripRequest, signal?: AbortSignal) =>
    request<TripPlan>('/api/trips', { method: 'POST', body: JSON.stringify(req), signal }),
  heatmap: (tripId: string, signal?: AbortSignal) =>
    request<HeatmapResponse>(`/api/trips/${tripId}/heatmap`, { signal }),
  geocode: (q: string, signal?: AbortSignal) =>
    request<{ results: Place[] }>(`/api/geocode?q=${encodeURIComponent(q)}`, { signal }),
}
