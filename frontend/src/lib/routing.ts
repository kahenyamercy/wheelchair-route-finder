import { useMutation, useQuery } from '@tanstack/react-query'
import type { LineString, MultiPolygon, Point, Polygon } from 'geojson'
import { apiFetch } from './api'

export interface Place {
  lat: number
  lng: number
  label: string
}

export interface Preferences {
  preset: string
  wheelchair_type: 'manual' | 'powered'
  maximum_incline: string
  maximum_sloped_kerb: string
  minimum_width_m: string | null
  smoothness_type: string | null
  avoid_steps: boolean
}

export interface Choice {
  value: string
  label: string
}

export interface PreferenceOptions {
  presets: { value: string; label: string; values: Partial<Preferences> }[]
  wheelchair_type: Choice[]
  maximum_incline: Choice[]
  maximum_sloped_kerb: Choice[]
  smoothness_type: Choice[]
  defaults: Preferences
  note: string
}

export interface RouteBarrier {
  id: string
  reference: string
  category: string
  category_label: string
  permanence: string
  location: { lat: number; lng: number }
  geometry: Point | LineString | Polygon | MultiPolygon | null
  avoid_buffer_m: number
}

export interface RouteWarning {
  kind: string
  message: string
}

export interface Instruction {
  instruction: string
  name: string
  distance_m: number
  duration_s: number
  type: number
  way_points?: number[]
}

export interface Obstacle {
  source: 'report' | 'osm'
  kind: string
  label: string
  reference: string
  permanence: string
  location: { lat: number; lng: number }
  distance_from_route_m: number
  along_m: number
  on_route: boolean
}

interface RouteBase {
  id: string
  restrictions_applied: string[]
  disclaimer: string
  warnings: RouteWarning[]
  barriers: { considered: number; avoided: RouteBarrier[]; not_avoided: RouteBarrier[]; near_route: RouteBarrier[] }
}

export interface RouteOk extends RouteBase {
  status: 'ok'
  route: {
    geometry: LineString
    distance_m: number
    duration_s: number
    ascent_m: number | null
    descent_m: number | null
    elevation_available: boolean
    instructions: Instruction[]
  }
  obstacles: Obstacle[]
  provider_notes: string[]
  provider: { name: string; attribution: string }
  comparison?:
    | { available: true; label: string; distance_m: number; duration_s: number; geometry: LineString; restrictions: string;
        difference: { distance_m: number; duration_s: number } }
    | { available: false; label: string; message: string }
}

export interface RouteNoRoute extends RouteBase {
  status: 'no_route'
  reason: string
  message: string
  /** What blocked the route: the user's own limits/barriers, or the map itself. */
  diagnosis?: 'settings' | 'map' | null
  suggestions: string[]
}

export type RouteResult = RouteOk | RouteNoRoute

export function usePreferenceOptions() {
  return useQuery({
    queryKey: ['preference-options'],
    queryFn: () => apiFetch<PreferenceOptions>('/preferences/options/'),
    staleTime: Infinity,
  })
}

export function usePlanRoute() {
  return useMutation({
    mutationFn: (input: { origin: Place; destination: Place; preferences: Preferences; compare: boolean }) =>
      apiFetch<RouteResult>('/routes/', {
        method: 'POST',
        timeoutMs: 40_000,
        body: {
          origin: { lat: +input.origin.lat.toFixed(6), lng: +input.origin.lng.toFixed(6) },
          destination: { lat: +input.destination.lat.toFixed(6), lng: +input.destination.lng.toFixed(6) },
          preferences: input.preferences,
          compare: input.compare,
        },
      }),
  })
}

export function formatDuration(s: number) {
  const min = Math.max(1, Math.round(s / 60))
  return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${min % 60} min`
}

/** "-1.2884,36.8233" → {lat, lng} (validated), else null. */
export function parseLatLng(value: string | null): { lat: number; lng: number } | null {
  if (!value) return null
  const m = value.split(',').map(Number)
  if (m.length !== 2 || m.some((n) => !Number.isFinite(n)) || Math.abs(m[0]) > 90 || Math.abs(m[1]) > 180) return null
  return { lat: m[0], lng: m[1] }
}
