import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { feature, mockFetch, renderRoute, SUMMARY } from '../test/utils'

vi.mock('../components/map/BuildingMiniMap', () => ({
  BuildingMiniMap: ({ selectedEntranceId }: { selectedEntranceId?: string }) => <div data-testid="mini-map">{selectedEntranceId}</div>,
}))

const DETAIL = {
  ...SUMMARY,
  photos: [], completeness: { recorded: 2, total: 3, checked: 1, last_checked_at: '2026-11-15T09:00:00Z' },
  description: '', website: 'https://example.org', phone: '+254 700 000000', updated_at: '2026-11-29T10:00:00Z',
  data_notice: 'Some details have been checked on site. Each item shows its own status.',
  osm: { type: 'way', id: 1001, url: 'https://www.openstreetmap.org/way/1001', attribution: '© OpenStreetMap contributors (ODbL).' },
  features: [
    feature('step_free_entrance', 'Step-free entrance', 'yes', { verification_status: 'verified', source: 'admin_survey',
      source_label: 'Administrator site survey', last_verified_at: '2026-11-15T09:00:00Z' }),
    feature('elevator', 'Lift / elevator', 'unknown'),
    feature('accessible_toilet', 'Accessible washroom', 'no', { source_label: 'User report' }),
  ],
  entrances: [
    { id: 'e1', name: 'Main entrance', is_main: true, location: { lat: -1.288, lng: 36.823 }, source: 'osm',
      features: [feature('entrance_width', 'Entrance width', 'yes', { numeric_value: '120.00', unit: 'cm', value_label: '120 cm' })] },
    { id: 'e2', name: 'Side gate', is_main: false, location: { lat: -1.2881, lng: 36.8231 }, source: 'osm',
      features: [feature('step_free_entrance', 'Step-free entrance', 'no')] },
  ],
}

function serve(body: unknown, status = 200) {
  mockFetch((url) => (url.includes('/buildings/b1/') ? { status, body } : url.endsWith('/auth/refresh/') ? { status: 401, body: {} } : undefined))
}

describe('BuildingPage', () => {
  it('shows known details first and folds the gaps into one line', async () => {
    serve(DETAIL)
    renderRoute('/buildings/b1')
    expect(await screen.findByRole('heading', { level: 1, name: 'Test General Hospital' })).toBeInTheDocument()
    const known = screen.getByRole('heading', { name: 'What we know' }).parentElement!
    const rows = within(known).getAllByRole('listitem')

    expect(within(rows[0]).getByText('Step-free entrance')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Yes')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Checked on site')).toBeInTheDocument()
    expect(within(rows[0]).getByText(/Administrator site survey · Checked 15 Nov 2026/)).toBeInTheDocument()
    expect(within(rows[1]).getByText('No')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Not checked yet')).toBeInTheDocument()

    // Unknown: one summary line, never "No"; the full row is still there when opened.
    const gaps = within(known).getByText(/Not recorded yet \(1\)/).closest('details')!
    expect(within(gaps.querySelector('summary')!).getByText('Lift / elevator')).toBeInTheDocument()
    await userEvent.click(within(gaps).getByText(/Not recorded yet \(1\)/))
    expect(within(gaps).getByText('No information yet')).toBeInTheDocument()
    expect(within(gaps).queryByText('No')).not.toBeInTheDocument()
    expect(within(gaps).getByText(/does not mean “no”/)).toBeInTheDocument()
  })

  it('uses a neutral mark, not a tick, when nothing is checked on site', async () => {
    serve({ ...DETAIL, completeness: { recorded: 1, total: 3, checked: 0, last_checked_at: null } })
    renderRoute('/buildings/b1')
    const line = await screen.findByText('Not checked on site yet')
    expect(line.querySelector('.text-success')).toBeNull()
  })

  it('lets the user choose an entrance and shows its details', async () => {
    serve(DETAIL)
    renderRoute('/buildings/b1')
    const mainRadio = await screen.findByRole('radio', { name: /main entrance/i })
    expect(mainRadio).toBeChecked() // main entrance selected by default
    expect(screen.getByText('120 cm')).toBeInTheDocument()
    expect(screen.getByTestId('mini-map')).toHaveTextContent('e1')

    await userEvent.click(screen.getByRole('radio', { name: /side gate/i }))
    expect(screen.getByRole('heading', { name: 'Side gate' })).toBeInTheDocument()
    expect(screen.queryByText('120 cm')).not.toBeInTheDocument()
    expect(screen.getByTestId('mini-map')).toHaveTextContent('e2')
  })

  it('shows contact links and OpenStreetMap attribution', async () => {
    serve(DETAIL)
    renderRoute('/buildings/b1')
    expect(await screen.findByRole('link', { name: /website/i })).toHaveAttribute('href', 'https://example.org')
    expect(screen.getByRole('link', { name: /\+254 700 000000/ })).toHaveAttribute('href', 'tel:+254700000000')
    expect(screen.getByRole('link', { name: /openstreetmap/i })).toHaveAttribute('href', 'https://www.openstreetmap.org/way/1001')
    expect(screen.getByText(/ODbL/)).toBeInTheDocument()
  })

  it('flags demonstration records', async () => {
    serve({ ...DETAIL, source: 'demo', osm: null, data_notice: 'Demonstration record. This is not a real building.' })
    renderRoute('/buildings/b1')
    expect(await screen.findByText('Demonstration record. This is not a real building.')).toBeInTheDocument()
  })

  it('handles a missing building', async () => {
    serve({ error: { code: 'not_found', message: 'Not found.' } }, 404)
    renderRoute('/buildings/b1')
    expect(await screen.findByRole('heading', { name: 'Building not found' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })
})


describe('completeness, photos and helping others', () => {
  it('shows how much is recorded and checked', async () => {
    serve(DETAIL)
    renderRoute('/buildings/b1')
    expect(await screen.findByText('2 of 3 details recorded')).toBeInTheDocument()
    expect(screen.getByText(/1 checked on site, 15 Nov 2026/)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: '2 of 3 details recorded' })).toBeInTheDocument()
  })

  it('shows public photos with descriptive text', async () => {
    serve({ ...DETAIL, photos: [{ id: 'p1', url: 'http://x/media/p1/?sig=s', width: 10, height: 10, entrance: 'e1', taken: '2026-11-20T10:00:00Z' }] })
    renderRoute('/buildings/b1')
    expect(await screen.findByRole('img', { name: /Photo 1 of Test General Hospital, Main entrance, added 20 Nov 2026/ }))
      .toHaveAttribute('src', 'http://x/media/p1/?sig=s')
  })

  it('invites visitors to sign in before answering', async () => {
    serve(DETAIL)
    renderRoute('/buildings/b1')
    expect(await screen.findByRole('heading', { name: /Been here\? Help others/ })).toBeInTheDocument()
    expect(screen.getByText(/1 details about this place are not recorded yet/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sign in to answer' })).toHaveAttribute('href', '/login?next=%2Fbuildings%2Fb1')
  })
})
