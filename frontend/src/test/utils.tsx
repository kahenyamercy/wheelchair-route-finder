import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { vi } from 'vitest'
import { routes } from '../App'

export function renderRoute(path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  return render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

type Handler = (url: string) => { status?: number; body?: unknown } | undefined

/** Stub global fetch with a URL-based handler. Unhandled URLs return 404. */
export function mockFetch(handler: Handler) {
  const fn = vi.fn(async (input: RequestInfo | URL) => {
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
