import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { apiFetch } from './api'

export type TriState = 'yes' | 'no' | 'limited' | 'unknown'
export type Verification = 'verified' | 'unverified' | 'unknown'

export interface LatLng {
  lat: number
  lng: number
}

export interface AccessSummary {
  step_free_entrance: { value: TriState; verification: Verification }
  counts: Record<TriState, number>
  verified_count: number
}

export interface BuildingSummary {
  id: string
  name: string
  category: string
  category_label: string
  address: string
  location: LatLng
  coverage_area: { slug: string; name: string } | null
  source: string
  distance_m: number | null
  access: AccessSummary
}

export interface Feature {
  id: string
  feature_type: string
  label: string
  value_state: TriState
  value_label: string
  numeric_value: string | null
  unit: string
  text_value: string
  verification_status: Verification
  source: string
  source_label: string
  last_verified_at: string | null
  reverify_by: string | null
  updated_at: string
  evidence_count: number
}

export interface Entrance {
  id: string
  name: string
  is_main: boolean
  location: LatLng
  source: string
  features: Feature[]
}

export interface BuildingPhoto {
  id: string
  url: string
  width: number
  height: number
  entrance: string | null
  taken: string
}

export interface BuildingDetail extends BuildingSummary {
  photos: BuildingPhoto[]
  completeness: { recorded: number; total: number; checked: number; last_checked_at: string | null }
  description: string
  website: string
  phone: string
  features: Feature[]
  entrances: Entrance[]
  osm: { type: string; id: number; url: string; attribution: string } | null
  data_notice: string
  updated_at: string
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface Category {
  value: string
  label: string
  count: number
}

export interface Marker {
  id: string
  name: string
  category: string
  category_label: string
  lat: number
  lng: number
  step_free: TriState
}

export interface SearchParams {
  q?: string
  category?: string
  known?: string
  lat?: number
  lng?: number
}

function toQuery(params: Record<string, string | number | undefined>) {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') qs.set(k, String(v))
  return qs.toString()
}

export function useBuildingSearch(params: SearchParams, enabled = true) {
  return useInfiniteQuery({
    queryKey: ['buildings', params],
    queryFn: ({ pageParam }) =>
      apiFetch<Page<BuildingSummary>>(
        `/buildings/?${toQuery({ ...params, lat: params.lat?.toFixed(6), lng: params.lng?.toFixed(6), page: pageParam })}`,
      ),
    initialPageParam: 1,
    getNextPageParam: (last, all) => (last.next ? all.length + 1 : undefined),
    enabled,
  })
}

export function useBuilding(id: string | undefined) {
  return useQuery({
    queryKey: ['building', id],
    queryFn: () => apiFetch<BuildingDetail>(`/buildings/${id}/`),
    enabled: !!id,
  })
}

export function useCategories() {
  return useQuery({
    queryKey: ['categories'],
    queryFn: () => apiFetch<Category[]>('/buildings/categories/'),
    staleTime: 10 * 60 * 1000,
  })
}

export function useMarkers(bbox: string | null, category?: string, known = false) {
  return useQuery({
    queryKey: ['markers', bbox, category, known],
    queryFn: () => apiFetch<{ count: number; known_count: number; truncated: boolean; results: Marker[] }>(
      `/buildings/map/?${toQuery({ bbox: bbox ?? '', category, known: known ? 'true' : undefined })}`,
    ),
    enabled: !!bbox,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  })
}

export function formatDistance(m: number) {
  return m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`
}

export function formatDate(iso: string | null) {
  if (!iso) return null
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

export interface AreaProgress { slug: string; name: string; places: number; known: number; checked: number }

/** How much of each area is known. Counts only real answers; demo data is excluded by the API. */
export function useCoverageProgress() {
  return useQuery({ queryKey: ['coverage-progress'], queryFn: () => apiFetch<AreaProgress[]>('/buildings/coverage/') })
}

export interface WantedPlace {
  id: string
  name: string
  category: string
  category_label: string
  reason: string
  area: string | null
  location: { lat: number; lng: number }
}

export function useMostWanted(area?: string) {
  return useQuery({
    queryKey: ['most-wanted', area],
    queryFn: () => apiFetch<{ count: number; results: WantedPlace[] }>(`/buildings/most-wanted/?${toQuery({ area, limit: '30' })}`),
  })
}
