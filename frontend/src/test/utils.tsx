import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { vi } from 'vitest'
import { routes } from '../App'
import { AuthProvider } from '../lib/auth'

export function renderRoute(path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>,
  )
}

type Handler = (url: string) => { status?: number; body?: unknown } | undefined

/** Stub global fetch with a URL-based handler. Unhandled URLs return 404. */
export function mockFetch(handler: Handler) {
  const fn = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
    const url = String(input)
    const r = handler(url) ?? { status: 404, body: { error: { code: 'not_found', message: 'Not found' } } }
    return new Response(r.body === undefined ? '' : JSON.stringify(r.body), { status: r.status ?? 200 })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

export const AREAS = [
  {
    id: 'a1', slug: 'nairobi-cbd', name: 'Nairobi CBD', city: 'Nairobi', country_code: 'KE',
    boundary_source: 'Approximate',
    boundary: { type: 'MultiPolygon', coordinates: [[[[36.816, -1.2785], [36.829, -1.279], [36.83, -1.2915], [36.816, -1.2785]]]] },
  },
  {
    id: 'a2', slug: 'westlands', name: 'Westlands', city: 'Nairobi', country_code: 'KE',
    boundary_source: 'Approximate',
    boundary: { type: 'MultiPolygon', coordinates: [[[[36.796, -1.256], [36.815, -1.258], [36.812, -1.276], [36.796, -1.256]]]] },
  },
]

export function feature(type: string, label: string, value: string, extra: Record<string, unknown> = {}) {
  return {
    id: `f-${type}-${Math.random()}`, feature_type: type, label, value_state: value,
    value_label: { yes: 'Yes', no: 'No', limited: 'Partly', unknown: 'Not recorded yet' }[value],
    numeric_value: null, unit: '', text_value: '', verification_status: value === 'unknown' ? 'unknown' : 'unverified',
    source: value === 'unknown' ? 'osm' : 'osm', source_label: 'OpenStreetMap', last_verified_at: null,
    reverify_by: null, updated_at: '2026-11-20T10:00:00Z', evidence_count: 0, ...extra,
  }
}

export const SUMMARY = {
  id: 'b1', name: 'Test General Hospital', category: 'hospital', category_label: 'Hospital or clinic',
  address: '12 Test Road', location: { lat: -1.288, lng: 36.823 }, coverage_area: { slug: 'nairobi-cbd', name: 'Nairobi CBD' },
  source: 'osm', distance_m: null,
  access: { step_free_entrance: { value: 'yes', verification: 'verified' }, counts: { yes: 2, no: 1, limited: 0, unknown: 8 }, verified_count: 1 },
}
