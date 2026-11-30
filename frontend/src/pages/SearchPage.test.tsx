import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { mockFetch, renderRoute, SUMMARY } from '../test/utils'

const CATS = [{ value: 'hospital', label: 'Hospital or clinic', count: 3 }, { value: 'bank', label: 'Bank', count: 1 }]
const page = (results: unknown[], count = results.length, next: string | null = null) => ({ count, next, previous: null, results })

describe('SearchPage', () => {
  it('searches from the URL and shows accessible result cards', async () => {
    const fetchFn = mockFetch((url) => {
      if (url.endsWith('/buildings/categories/')) return { body: CATS }
      if (url.includes('/buildings/?')) return { body: page([SUMMARY, { ...SUMMARY, id: 'b2', name: 'Quiet Bank', category_label: 'Bank',
        access: { ...SUMMARY.access, step_free_entrance: { value: 'unknown', verification: 'unknown' }, counts: { yes: 0, no: 0, limited: 0, unknown: 11 } } }]) }
      return undefined
    })
    renderRoute('/search?q=test')
    expect(await screen.findByText(/2 buildings · “test”/)).toBeInTheDocument()
    expect(fetchFn.mock.calls.some(([u]) => String(u).includes('/buildings/?q=test&page=1'))).toBe(true)

    const cards = screen.getAllByRole('link', { name: /hospital|bank/i })
    expect(cards[0]).toHaveAttribute('href', '/buildings/b1')
    expect(within(cards[0]).getByText('Yes')).toBeInTheDocument()
    expect(within(cards[0]).getByText('Checked on site')).toBeInTheDocument()
    expect(within(cards[0]).getByText('3 of 11 accessibility details recorded')).toBeInTheDocument()
    // Unknown is shown as its own state, never as "No", and has no verification badge.
    expect(within(cards[1]).getByText('Not recorded yet')).toBeInTheDocument()
    expect(within(cards[1]).queryByText('No')).not.toBeInTheDocument()
    expect(within(cards[1]).getByText('0 of 11 accessibility details recorded')).toBeInTheDocument()
  })

  it('filters by category through the server, not in the browser', async () => {
    const fetchFn = mockFetch((url) => {
      if (url.endsWith('/buildings/categories/')) return { body: CATS }
      if (url.includes('/buildings/?')) return { body: page([]) }
      return undefined
    })
    renderRoute('/search')
    await screen.findByRole('option', { name: 'Bank (1)' })
    await userEvent.selectOptions(screen.getByLabelText('Type of place'), 'bank')
    await screen.findByText('No buildings found.')
    expect(fetchFn.mock.calls.some(([u]) => String(u).includes('category=bank'))).toBe(true)
    expect(screen.getByRole('heading', { name: 'Nothing matched' })).toBeInTheDocument()
  })

  it('loads more results page by page', async () => {
    const many = Array.from({ length: 20 }, (_, i) => ({ ...SUMMARY, id: `b${i}`, name: `Block ${i}` }))
    mockFetch((url) => {
      if (url.includes('page=2')) return { body: page([{ ...SUMMARY, id: 'last', name: 'Last Block' }], 21) }
      if (url.includes('/buildings/?')) return { body: page(many, 21, 'next') }
      return { body: [] }
    })
    renderRoute('/search')
    await userEvent.click(await screen.findByRole('button', { name: 'Show more (20 of 21)' }))
    expect(await screen.findByText('Last Block')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /show more/i })).not.toBeInTheDocument()
  })

  it('searches near the user with their position', async () => {
    const fetchFn = mockFetch((url) => (url.includes('/buildings/?') ? { body: page([{ ...SUMMARY, distance_m: 320 }]) } : { body: [] }))
    vi.stubGlobal('navigator', { ...navigator, onLine: true, geolocation: {
      getCurrentPosition: (ok: PositionCallback) => ok({ coords: { latitude: -1.2884, longitude: 36.8233, accuracy: 10 } } as GeolocationPosition) } })
    renderRoute('/search')
    await userEvent.click(screen.getByRole('button', { name: 'Near me' }))
    expect(await screen.findByText(/320 m/)).toBeInTheDocument()
    expect(fetchFn.mock.calls.some(([u]) => String(u).includes('lat=-1.288400&lng=36.823300'))).toBe(true)
    expect(screen.getByRole('button', { name: 'Near me (on)' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('explains a refused location and keeps searching without it', async () => {
    mockFetch((url) => (url.includes('/buildings/?') ? { body: page([SUMMARY]) } : { body: [] }))
    vi.stubGlobal('navigator', { ...navigator, onLine: true, geolocation: {
      getCurrentPosition: (_: PositionCallback, fail: PositionErrorCallback) => fail({ code: 1 } as GeolocationPositionError) } })
    renderRoute('/search?near=1')
    expect(await screen.findByRole('alert')).toHaveTextContent(/permission was declined/i)
    expect(await screen.findByText('Test General Hospital')).toBeInTheDocument()
  })

  it('shows a retry when the server fails', async () => {
    mockFetch((url) => (url.includes('/buildings/?') ? { status: 503, body: { error: { code: 'database_unavailable', message: 'The service is temporarily unavailable.' } } } : { body: [] }))
    renderRoute('/search')
    expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
