import { useQuery } from '@tanstack/react-query'
import type { MultiPolygon } from 'geojson'
import { apiFetch } from './api'

export interface Health {
  status: 'ok' | 'degraded'
  database: string
  postgis: string
}

export interface CoverageArea {
  id: string
  slug: string
  name: string
  city: string
  country_code: string
  boundary_source: string
  boundary: MultiPolygon
}

export interface CoverageCheck {
  inside: boolean
  area: { slug: string; name: string } | null
  nearest_area: { slug: string; name: string } | null
  distance_m: number | null
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: () => apiFetch<Health>('/health/', { timeoutMs: 8000 }),
    refetchInterval: 60_000,
    retry: 1,
  })
}

export function useCoverageAreas() {
  return useQuery({
    queryKey: ['coverage-areas'],
    queryFn: () => apiFetch<CoverageArea[]>('/coverage-areas/'),
    staleTime: 60 * 60 * 1000, // boundaries rarely change
  })
}

export function checkCoverage(lat: number, lng: number) {
  const qs = new URLSearchParams({ lat: lat.toFixed(6), lng: lng.toFixed(6) })
  return apiFetch<CoverageCheck>(`/coverage-areas/check/?${qs}`)
}
