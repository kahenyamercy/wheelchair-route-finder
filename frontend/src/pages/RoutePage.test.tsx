import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mockFetch, renderRoute } from '../test/utils'

type MapProps = { origin: unknown; destination: unknown; result: unknown; pick: string | null; onPick: (t: string, lat: number, lng: number) => void; follow?: boolean; userPosition?: unknown }
const mapProps: MapProps[] = []
vi.mock('../components/map/RouteMap', () => ({
  RouteMap: (p: MapProps) => {
    mapProps.push(p)
    return <div data-testid="route-map" />
  },
}))

const OPTIONS = {
  presets: [
    { value: 'manual_cautious', label: 'Manual — cautious', values: { wheelchair_type: 'manual', maximum_incline: '3', maximum_sloped_kerb: '0.03', smoothness_type: 'good' } },
    { value: 'manual_standard', label: 'Manual — standard', values: { wheelchair_type: 'manual', maximum_incline: '6', maximum_sloped_kerb: '0.06', smoothness_type: null } },
  ],
  wheelchair_type: [{ value: 'manual', label: 'Manual' }, { value: 'powered', label: 'Powered' }],
  maximum_incline: ['3', '6', '10', '15', 'any'].map((v) => ({ value: v, label: v === 'any' ? 'No limit' : `Up to ${v}%` })),
  maximum_sloped_kerb: ['0.03', '0.06', '0.1', 'any'].map((v) => ({ value: v, label: v })),
  smoothness_type: [{ value: 'good', label: 'Good' }],
  defaults: { preset: 'manual_standard', wheelchair_type: 'manual', maximum_incline: '6', maximum_sloped_kerb: '0.06', smoothness_type: null, avoid_steps: true, minimum_width_m: null },
  note: 'Presets are starting points. Choose what is safe for you.',
}

const OK = {
  id: 'r1', status: 'ok', profile: 'wheelchair',
  route: { geometry: { type: 'LineString', coordinates: [[36.82, -1.288], [36.826, -1.288]] }, distance_m: 668, duration_s: 600,
    ascent_m: 5, descent_m: 0, elevation_available: true,
    instructions: [{ instruction: 'Head east on Test Street', name: 'Test Street', distance_m: 400, duration_s: 360, type: 11 },
      { instruction: 'Arrive at destination', name: '-', distance_m: 0, duration_s: 0, type: 10 }] },
  restrictions_applied: ['Wheelchair: manual', 'Steps avoided', 'Slopes up to 6%', 'Sloped kerbs up to 6 cm'],
  barriers: { considered: 2, avoided: [{ id: 'x', reference: 'BR-ABC234', category: 'stairs', category_label: 'Stairs', permanence: 'permanent', location: { lat: -1.2881, lng: 36.823 }, geometry: null, avoid_buffer_m: 8 }], not_avoided: [], near_route: [] },
  warnings: [{ kind: 'missing_data', message: 'About 60% of this route has no recorded surface type in OpenStreetMap.' }],
  obstacles: [], provider_notes: [], disclaimer: 'This route is calculated from OpenStreetMap data and reported barriers. It is not guaranteed to be safe or step-free.',
  provider: { name: 'openrouteservice', attribution: 'Routing © openrouteservice.org by HeiGIT' },
}

function server(routeResponse: { status?: number; body: unknown }) {
  return mockFetch((url) => {
    if (url.endsWith('/preferences/options/')) return { body: OPTIONS }
    if (url.endsWith('/routes/')) return routeResponse
    if (url.includes('/buildings/?')) return { body: { count: 1, next: null, previous: null, results: [
      { id: 'b1', name: 'Test General Hospital', category_label: 'Hospital or clinic', location: { lat: -1.2884, lng: 36.8233 }, coverage_area: { slug: 'nairobi-cbd', name: 'Nairobi CBD' } }] } }
    return undefined
  })
}

function stubGeo() {
  vi.stubGlobal('navigator', { ...navigator, onLine: true, geolocation: {
    getCurrentPosition: (ok: PositionCallback) => ok({ coords: { latitude: -1.288, longitude: 36.82, accuracy: 15 } } as GeolocationPosition) } })
}

async function routeFromHereToUrlDestination() {
  stubGeo()
  renderRoute('/route?to=-1.288,36.826&toLabel=Test%20General%20Hospital')
  expect(await screen.findByText('Test General Hospital')).toBeInTheDocument()
  await userEvent.click(screen.getAllByRole('button', { name: /my location/i })[0])
  await screen.findByText('Your location')
  await screen.findByText(/slope ≤ 6%/)
}

beforeEach(() => {
  mapProps.length = 0
  sessionStorage.clear()
})

describe('RoutePage', () => {
  it('plans a route with the chosen settings and shows the result honestly', async () => {
    const fetchFn = server({ body: OK })
    await routeFromHereToUrlDestination()
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))

    expect(await screen.findByText('668 m')).toBeInTheDocument()
    expect(screen.getByText('10 min')).toBeInTheDocument()
    expect(screen.getByText(/not guaranteed to be safe/)).toBeInTheDocument()
    expect(screen.getByText(/60% of this route has no recorded surface/)).toBeInTheDocument()
    expect(screen.getByText('Slopes up to 6%')).toBeInTheDocument()
    expect(screen.getByText(/1 reported barrier avoided/)).toBeInTheDocument()
    const directions = screen.getByRole('heading', { name: 'Directions' }).closest('section')!
    expect(within(directions).getByText('Head east on Test Street')).toBeInTheDocument()
    expect(within(directions).getByText('400 m')).toBeInTheDocument()

    const call = fetchFn.mock.calls.find(([u]) => String(u).endsWith('/routes/'))!
    const body = JSON.parse((call[1] as RequestInit).body as string)
    expect(body).toMatchObject({ origin: { lat: -1.288, lng: 36.82 }, destination: { lat: -1.288, lng: 36.826 },
      preferences: { maximum_incline: '6', avoid_steps: true }, compare: false })
    expect(mapProps.at(-1)?.result).toMatchObject({ id: 'r1' })
  })

  it('applies a preset and sends the changed limits', async () => {
    const fetchFn = server({ body: OK })
    await routeFromHereToUrlDestination()
    await userEvent.click(screen.getByText('Wheelchair settings'))
    await userEvent.selectOptions(screen.getByLabelText('Starting point'), 'manual_cautious')
    expect(screen.getByLabelText('Steepest slope')).toHaveValue('3')
    await userEvent.selectOptions(screen.getByLabelText('Narrowest path'), '0.90')
    expect(screen.getByLabelText('Starting point')).toHaveValue('custom') // any edit → custom
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    await screen.findByText('668 m')
    const body = JSON.parse((fetchFn.mock.calls.find(([u]) => String(u).endsWith('/routes/'))![1] as RequestInit).body as string)
    expect(body.preferences).toMatchObject({ maximum_incline: '3', maximum_sloped_kerb: '0.03', minimum_width_m: '0.90', smoothness_type: 'good' })
  })

  it('explains when no wheelchair route exists and offers no walking fallback', async () => {
    server({ body: { id: 'r2', status: 'no_route', reason: 'no_route', message: 'No wheelchair route was found between these points with your settings.',
      suggestions: ['Your slope limit is 3%. If a steeper slope is safe for you, raising it may make a route possible.'],
      restrictions_applied: [], disclaimer: '', warnings: [], barriers: { considered: 0, avoided: [], not_avoided: [], near_route: [] } } })
    await routeFromHereToUrlDestination()
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    expect(await screen.findByRole('heading', { name: 'No suitable wheelchair route found' })).toBeInTheDocument()
    expect(screen.getByText(/do not switch to ordinary walking directions/)).toBeInTheDocument()
    expect(screen.getByText(/slope limit is 3%/)).toBeInTheDocument()
    expect(screen.queryByText('Distance')).not.toBeInTheDocument()
  })

  it('says plainly when the map itself has no step-free path', async () => {
    server({ body: { id: 'r3', status: 'no_route', reason: 'no_route', message: 'No wheelchair route was found between these points with your settings.',
      diagnosis: 'map',
      suggestions: ['Even without any limits, the map has no step-free path between these points.', 'Footways here may be missing.'],
      restrictions_applied: [], disclaimer: '', warnings: [], barriers: { considered: 0, avoided: [], not_avoided: [], near_route: [] } } })
    await routeFromHereToUrlDestination()
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    expect(await screen.findByText('The map has no step-free path.')).toBeInTheDocument()
    expect(screen.getAllByText(/Even without any limits/)).toHaveLength(1)
    expect(screen.getByText('Footways here may be missing.').tagName).toBe('LI')
  })

  it('labels the walking comparison as a baseline only', async () => {
    server({ body: { ...OK, comparison: { available: true, label: 'Ordinary walking route — shown for comparison only. Not recommended for wheelchair use.',
      distance_m: 520, duration_s: 400, geometry: OK.route.geometry, restrictions: 'No wheelchair limits were applied and reported barriers were not avoided.',
      difference: { distance_m: 148, duration_s: 200 } } } })
    await routeFromHereToUrlDestination()
    await userEvent.click(screen.getByRole('checkbox', { name: /ordinary walking route/i }))
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    expect(await screen.findByText(/Not recommended for wheelchair use/)).toBeInTheDocument()
    expect(screen.getByText(/wheelchair route is 148 m longer/)).toBeInTheDocument()
  })

  it('shows server errors and keeps the form usable', async () => {
    server({ status: 503, body: { error: { code: 'routing_not_configured', message: 'Routing is not set up on this server yet (missing OpenRouteService key).' } } })
    await routeFromHereToUrlDestination()
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('missing OpenRouteService key')
    expect(screen.getByRole('button', { name: 'Find wheelchair route' })).toBeEnabled()
  })

  it('sets points by tapping the map and by building search', async () => {
    server({ body: OK })
    renderRoute('/route')
    await userEvent.click(screen.getAllByRole('button', { name: 'Choose on map' })[0])
    expect(screen.getByText('Tap the map to set the start (A)')).toBeInTheDocument()
    act(() => mapProps.at(-1)!.onPick('origin', -1.2879, 36.8211))
    expect(await screen.findByText(/Point on map \(-1.28790, 36.82110\)/)).toBeInTheDocument()

    await userEvent.type(screen.getByRole('searchbox', { name: /to: search a building/i }), 'hosp')
    await userEvent.click(await screen.findByRole('button', { name: /Test General Hospital/ }))
    expect(screen.getByRole('button', { name: 'Find wheelchair route' })).toBeEnabled()
  })

  it('needs both points and a connection', async () => {
    server({ body: OK })
    renderRoute('/route')
    expect(screen.getByRole('button', { name: 'Find wheelchair route' })).toBeDisabled()
    expect(screen.getByText('Choose a start and a destination first.')).toBeInTheDocument()
    act(() => { window.dispatchEvent(new Event('offline')) })
    expect(await screen.findByText(/You are offline/)).toBeInTheDocument()
    // The data library tracks connectivity globally; restore it for the next tests.
    act(() => { window.dispatchEvent(new Event('online')) })
  })
})


// ---------------------------------------------------------------- navigation with voice
const NAV_OK = {
  ...OK,
  route: { ...OK.route, distance_m: 333, duration_s: 300,
    geometry: { type: 'LineString', coordinates: [[36.82, -1.288], [36.822, -1.288], [36.822, -1.287]] },
    instructions: [
      { instruction: 'Head east on Test Street', name: 'Test Street', distance_m: 222, duration_s: 200, type: 11, way_points: [0, 1] },
      { instruction: 'Turn left onto the footway', name: '-', distance_m: 111, duration_s: 100, type: 0, way_points: [1, 2] },
      { instruction: 'Arrive at your destination', name: '-', distance_m: 0, duration_s: 0, type: 10, way_points: [2, 2] }] },
  obstacles: [{ source: 'report', kind: 'open_drainage', label: 'Open drainage', reference: 'BR-DRN234', permanence: 'temporary',
    location: { lat: -1.288, lng: 36.8219 }, distance_from_route_m: 2, along_m: 210, on_route: true }],
}

function stubDevice() {
  const spoken: string[] = []
  let watcher: PositionCallback = () => {}
  vi.stubGlobal('SpeechSynthesisUtterance', class { text: string; lang = ''; rate = 1; voice = null; constructor(t: string) { this.text = t } })
  vi.stubGlobal('speechSynthesis', { speak: (u: { text: string }) => spoken.push(u.text), cancel: vi.fn(), getVoices: () => [] })
  vi.stubGlobal('navigator', { ...navigator, onLine: true, geolocation: {
    getCurrentPosition: (ok: PositionCallback) => ok({ coords: { latitude: -1.288, longitude: 36.82, accuracy: 10 } } as GeolocationPosition),
    watchPosition: (ok: PositionCallback) => { watcher = ok; return 1 },
    clearWatch: vi.fn(),
  } })
  const move = (lat: number, lng: number) => act(() => watcher({ coords: { latitude: lat, longitude: lng, accuracy: 8 } } as GeolocationPosition))
  return { spoken, move }
}

describe('Navigation with voice', () => {
  it('speaks turns and obstacle warnings as the user moves, then arrives', async () => {
    server({ body: NAV_OK })
    const { spoken, move } = stubDevice()
    renderRoute('/route?to=-1.287,36.822&toLabel=Test%20General%20Hospital')
    await userEvent.click(await screen.findByRole('button', { name: /my location/i }))
    await screen.findByText(/slope ≤ 6%/)
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Start navigation with voice' }))

    expect(screen.getByRole('heading', { level: 1, name: 'To Test General Hospital' })).toBeInTheDocument()
    expect(spoken[0]).toBe('Starting navigation. Head east on Test Street')
    expect(screen.getByText(/Your location stays on this phone/)).toBeInTheDocument()

    move(-1.288, 36.8216) // ~178 m along: turn ~45 m ahead, drainage ~32 m ahead
    expect(spoken).toContain('In 40 metres, turn left onto the footway')
    expect(spoken).toContain('Caution. Reported open drainage, in 30 metres.')
    expect(screen.getByRole('list', { name: 'Obstacles ahead' })).toHaveTextContent('Open drainage')
    expect(mapProps.at(-1)).toMatchObject({ follow: true, userPosition: { lat: -1.288, lng: 36.8216 } })

    move(-1.288, 36.8216) // same place again: nothing repeated
    expect(spoken.filter((t) => t.startsWith('In 40 metres')).length).toBe(1)

    move(-1.2871, 36.822) // ~322 m along: arriving
    expect(spoken.at(-1)).toBe('You have arrived. Check the entrance before you go in.')
    expect(screen.getByText('You have arrived')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'End' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Plan a wheelchair route' })).toBeInTheDocument()
  })

  it('notices when the user leaves the route and re-plans from there', async () => {
    const fetchFn = server({ body: NAV_OK })
    const { spoken, move } = stubDevice()
    renderRoute('/route?to=-1.287,36.822&toLabel=Test%20General%20Hospital')
    await userEvent.click(await screen.findByRole('button', { name: /my location/i }))
    await screen.findByText(/slope ≤ 6%/)
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Start navigation with voice' }))

    move(-1.2886, 36.8205) // ~65 m south of the route
    expect(screen.queryByText('You seem to be off the route.')).not.toBeInTheDocument() // one fix is not enough
    move(-1.2886, 36.8206)
    expect(await screen.findByText('You seem to be off the route.')).toBeInTheDocument()
    expect(spoken).toContain('You appear to be off the route. You can plan again from here.')

    await userEvent.click(screen.getByRole('button', { name: 'Plan again from here' }))
    await screen.findByText(/Starting navigation/, { selector: 'p' }).catch(() => null)
    const routeCalls = fetchFn.mock.calls.filter(([u]) => String(u).endsWith('/routes/'))
    expect(routeCalls).toHaveLength(2)
    expect(JSON.parse((routeCalls[1][1] as RequestInit).body as string).origin).toEqual({ lat: -1.2886, lng: 36.8206 })
    expect(await screen.findByRole('heading', { level: 1, name: 'To Test General Hospital' })).toBeInTheDocument()
  })

  it('can be muted and repeats the current instruction', async () => {
    server({ body: NAV_OK })
    const { spoken, move } = stubDevice()
    renderRoute('/route?to=-1.287,36.822&toLabel=Test%20General%20Hospital')
    await userEvent.click(await screen.findByRole('button', { name: /my location/i }))
    await screen.findByText(/slope ≤ 6%/)
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Start navigation with voice' }))
    await userEvent.click(screen.getByRole('button', { name: 'Voice on' }))
    const before = spoken.length
    move(-1.288, 36.8216)
    expect(spoken.length).toBe(before) // muted: shown, not spoken
    expect(screen.getByText('Turn left onto the footway')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Voice off' }))
    await userEvent.click(screen.getByRole('button', { name: 'Repeat' }))
    expect(spoken.at(-1)).toBe('In 40 metres, turn left onto the footway')
  })

  it('lists obstacles along the route before starting', async () => {
    server({ body: { ...NAV_OK, obstacles: [...NAV_OK.obstacles, { source: 'osm', kind: 'raised_kerb', label: 'Raised kerb (mapped in OpenStreetMap)',
      reference: 'node/77', permanence: 'permanent', location: { lat: -1.2875, lng: 36.822 }, distance_from_route_m: 6, along_m: 280, on_route: false }] } })
    stubDevice()
    renderRoute('/route?to=-1.287,36.822&toLabel=X')
    await userEvent.click(await screen.findByRole('button', { name: /my location/i }))
    await screen.findByText(/slope ≤ 6%/)
    await userEvent.click(screen.getByRole('button', { name: 'Find wheelchair route' }))
    const list = (await screen.findByRole('heading', { name: 'Obstacles along this route' })).closest('section')!
    expect(within(list).getByText('Open drainage')).toBeInTheDocument()
    expect(within(list).getByText(/Reported by a user · BR-DRN234 · on the route/)).toBeInTheDocument()
    expect(within(list).getByText(/From OpenStreetMap · 6 m beside the route/)).toBeInTheDocument()
    expect(within(list).getByText('210 m from start')).toBeInTheDocument()
  })
})
