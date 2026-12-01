import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { AREAS, mockFetch, renderRoute } from '../test/utils'

// Leaflet needs real layout; the map itself is covered by browser checks. Here we
// record what the page passes to it.
const mapProps: { areas?: unknown[]; userFix?: unknown; category?: string; knownOnly?: boolean }[] = []
vi.mock('../components/map/NairobiMap', () => ({
  NairobiMap: (props: { areas: unknown[]; userFix?: unknown; category?: string; knownOnly?: boolean }) => {
    mapProps.push(props)
    return <div data-testid="map">{props.areas.length} areas</div>
  },
  boundsOf: () => [[0, 0], [1, 1]],
}))

function mockGeolocation(impl: (ok: PositionCallback, fail: PositionErrorCallback) => void) {
  vi.stubGlobal('navigator', { ...navigator, onLine: true, geolocation: { getCurrentPosition: impl } })
}

const healthy = (url: string) => {
  if (url.endsWith('/health/')) return { body: { status: 'ok', database: 'ok', postgis: 'ok' } }
  if (url.endsWith('/coverage-areas/')) return { body: AREAS }
  return undefined
}

describe('HomePage', () => {
  it('loads coverage areas from the API and shows service status', async () => {
    mockFetch(healthy)
    renderRoute('/')
    expect(screen.getByRole('heading', { level: 1, name: /know the way/i })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: /nairobi cbd/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /westlands/i })).toBeInTheDocument()
    expect(await screen.findByText('Service online')).toBeInTheDocument()
    expect(screen.getByTestId('map')).toHaveTextContent('2 areas')
  })

  it('names the mapped areas from the API, so new areas need no code change', async () => {
    mockFetch((url) => url.endsWith('/coverage-areas/')
      ? { body: [...AREAS, { ...AREAS[0], id: 'a3', slug: 'juja', name: 'Juja', city: 'Juja' }] }
      : healthy(url))
    renderRoute('/')
    expect(await screen.findByText('Nairobi CBD · Westlands · Juja')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /juja/i })).toBeInTheDocument()
  })

  it('shows an error when the API is down', async () => {
    mockFetch(() => ({ status: 503, body: { status: 'degraded', database: 'unavailable', postgis: 'unknown' } }))
    renderRoute('/')
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not be loaded/i)
    expect(await screen.findByText('Service unavailable')).toBeInTheDocument()
  })

  it('search box sends the user to the results page', async () => {
    mockFetch((url) => url.includes('/buildings/?')
      ? { body: { count: 0, next: null, previous: null, results: [] } }
      : healthy(url))
    renderRoute('/')
    await userEvent.type(screen.getByLabelText('Search buildings'), 'clinic')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByRole('heading', { level: 1, name: /search buildings/i })).toBeInTheDocument()
    expect(screen.getByLabelText('Building name or street')).toHaveValue('clinic')
  })

  it('offers category filters from the API and a list view', async () => {
    mockFetch((url) => url.endsWith('/buildings/categories/')
      ? { body: [{ value: 'hospital', label: 'Hospital or clinic', count: 4 }, { value: 'hotel', label: 'Hotel', count: 0 }] }
      : healthy(url))
    renderRoute('/')
    const chip = await screen.findByRole('button', { name: 'Hospital or clinic' })
    expect(screen.queryByRole('button', { name: 'Hotel' })).not.toBeInTheDocument() // empty categories hidden
    await userEvent.click(chip)
    expect(chip).toHaveAttribute('aria-pressed', 'true')
    expect(mapProps.at(-1)).toMatchObject({ category: 'hospital' })
    expect(screen.getByRole('link', { name: /see these as a list/i })).toHaveAttribute('href', '/search?category=hospital')
  })

  it('shows how much of each area is known and links to the places to check', async () => {
    mockFetch((url) => url.endsWith('/buildings/coverage/')
      ? { body: [{ slug: AREAS[0].slug, name: AREAS[0].name, places: 351, known: 10, checked: 2 }] } : healthy(url))
    renderRoute('/')
    expect(await screen.findByText('10 of 351 places have known access · 2 checked on site')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Help fill the map/ })).toHaveAttribute('href', '/most-wanted')
  })

  it('can show only places with known access', async () => {
    mockFetch(healthy)
    renderRoute('/')
    await userEvent.click(screen.getByRole('checkbox', { name: 'Only show places with known access' }))
    expect(mapProps.at(-1)).toMatchObject({ knownOnly: true })
  })

  it('shows a text map key for marker symbols', () => {
    mockFetch(healthy)
    renderRoute('/')
    const key = screen.getByRole('list', { name: 'Map key' })
    for (const label of ['Step-free entrance', 'Partly step-free', 'Not step-free', 'Not recorded yet']) {
      expect(within(key).getByText(label)).toBeInTheDocument()
    }
  })

  it('locates the user and confirms they are inside a mapped area', async () => {
    const fetchFn = mockFetch((url) => {
      if (url.includes('/coverage-areas/check/')) {
        return { body: { inside: true, area: { slug: 'westlands', name: 'Westlands' }, nearest_area: null, distance_m: null } }
      }
      return healthy(url)
    })
    mockGeolocation((ok) => ok({ coords: { latitude: -1.2614, longitude: 36.8023, accuracy: 20 } } as GeolocationPosition))
    renderRoute('/')
    await userEvent.click(screen.getByRole('button', { name: /use my location/i }))
    expect(await screen.findByText(/inside westlands/i)).toBeInTheDocument()
    expect(fetchFn.mock.calls.some(([u]) => String(u).includes('lat=-1.261400&lng=36.802300'))).toBe(true)
    await waitFor(() => expect(mapProps.at(-1)?.userFix).toMatchObject({ lat: -1.2614 }))
  })

  it('warns with the distance when outside the mapped area', async () => {
    mockFetch((url) => url.includes('/check/')
      ? { body: { inside: false, area: null, nearest_area: { slug: 'westlands', name: 'Westlands' }, distance_m: 10234 } }
      : healthy(url))
    mockGeolocation((ok) => ok({ coords: { latitude: -1.3197, longitude: 36.7073, accuracy: 30 } } as GeolocationPosition))
    renderRoute('/')
    await userEvent.click(screen.getByRole('button', { name: /use my location/i }))
    expect(await screen.findByText(/about 10\.2 km from westlands/i)).toBeInTheDocument()
  })

  it('explains a denied location permission', async () => {
    mockFetch(healthy)
    mockGeolocation((_ok, fail) => fail({ code: 1, message: 'denied' } as GeolocationPositionError))
    renderRoute('/')
    await userEvent.click(screen.getByRole('button', { name: /use my location/i }))
    expect(await screen.findByText(/permission was declined/i)).toBeInTheDocument()
  })
})

describe('navigation', () => {
  it('has a skip link and labelled main navigation', () => {
    mockFetch(healthy)
    renderRoute('/')
    expect(screen.getByRole('link', { name: /skip to main content/i })).toHaveAttribute('href', '#main')
    const navs = screen.getAllByRole('navigation', { name: 'Main' })
    expect(within(navs[0]).getByRole('link', { name: /route/i })).toHaveAttribute('href', '/route')
  })

  it('asks visitors to sign in before reporting', async () => {
    mockFetch(healthy)
    renderRoute('/report')
    expect(await screen.findByRole('heading', { name: 'Please sign in' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login?next=%2Freport')
  })

  it('renders a not-found page for unknown URLs', () => {
    mockFetch(healthy)
    renderRoute('/nope')
    expect(screen.getByRole('heading', { name: /does not exist/i })).toBeInTheDocument()
  })
})
