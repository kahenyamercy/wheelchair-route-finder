import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { act } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { feature, mockFetch, renderRoute, SUMMARY } from '../test/utils'

vi.mock('../components/map/BuildingMiniMap', () => ({ BuildingMiniMap: () => <div /> }))

const USER = { id: 'u1', email: 'a@example.com', display_name: 'Amina', role: 'user', created_at: '' }
const MOD = { ...USER, id: 'm1', role: 'moderator', display_name: 'Mod' }
const DETAIL = {
  ...SUMMARY, id: 'b1', description: '', website: '', phone: '', updated_at: '2026-11-29T10:00:00Z', data_notice: 'x', osm: null,
  photos: [], completeness: { recorded: 0, total: 8, checked: 0, last_checked_at: null },
  features: [feature('elevator', 'Lift / elevator', 'unknown')],
  entrances: [{ id: 'e1', name: 'Main gate', is_main: true, location: { lat: -1.288, lng: 36.823 }, source: 'osm', features: [] }],
}

type Handler = (url: string, init?: RequestInit) => { status?: number; body?: unknown } | undefined
function server(user: typeof USER, extra: Handler) {
  localStorage.setItem('wrf.refresh', 'r')
  const calls: { url: string; init?: RequestInit }[] = []
  const fn = mockFetch((url) => {
    if (url.endsWith('/auth/refresh/')) return { body: { access: 'a', refresh: 'r' } }
    if (url.endsWith('/auth/me/')) return { body: user }
    return undefined
  })
  const base = fn.getMockImplementation()!
  fn.mockImplementation(async (input, init) => {
    const url = String(input)
    calls.push({ url, init })
    const r = extra(url, init)
    if (r) return new Response(r.body === undefined ? '' : JSON.stringify(r.body), { status: r.status ?? 200 })
    return base(input, init)
  })
  return calls
}

beforeEach(() => localStorage.clear())

describe('Been here? Help others', () => {
  it('sends only the answered questions, as a visitor contribution', async () => {
    const calls = server(USER, (url) => url.endsWith('/buildings/b1/') ? { body: DETAIL }
      : url.endsWith('/contributions/') ? { status: 201, body: { id: 'c1', status: 'pending' } } : undefined)
    renderRoute('/buildings/b1')
    await userEvent.click(await screen.findByRole('button', { name: 'Answer a few questions' }))
    const step = screen.getByRole('group', { name: /without steps/ })
    await userEvent.click(within(step).getByRole('radio', { name: 'Yes' }))
    await userEvent.click(within(screen.getByRole('group', { name: /working lift/ })).getByRole('radio', { name: 'Partly' }))
    await userEvent.type(screen.getByLabelText('Anything else? (optional)'), 'Ramp at the back gate.')
    await userEvent.click(screen.getByRole('button', { name: 'Send 2 answers' }))
    expect(await screen.findByText(/once a moderator has checked them/)).toBeInTheDocument()
    const fd = calls.find((c) => c.url.endsWith('/contributions/'))!.init!.body as FormData
    expect(JSON.parse(fd.get('answers') as string)).toEqual({ step_free_entrance: 'yes', elevator: 'limited' })
    expect(fd.get('note')).toBe('Ramp at the back gate.')
    expect(fd.get('entrance')).toBeNull()
  })

  it('asks entrance questions when an entrance is chosen', async () => {
    const calls = server(USER, (url) => url.endsWith('/buildings/b1/') ? { body: DETAIL }
      : url.endsWith('/contributions/') ? { status: 201, body: {} } : undefined)
    renderRoute('/buildings/b1')
    await userEvent.click(await screen.findByRole('button', { name: 'Answer a few questions' }))
    await userEvent.selectOptions(screen.getByLabelText('About'), 'e1')
    expect(screen.queryByRole('group', { name: /working lift/ })).not.toBeInTheDocument()
    await userEvent.click(within(screen.getByRole('group', { name: 'Is this entrance step-free?' })).getByRole('radio', { name: 'No' }))
    await userEvent.click(screen.getByRole('button', { name: 'Send 1 answer' }))
    await screen.findByText(/once a moderator has checked them/)
    const fd = calls.find((c) => c.url.endsWith('/contributions/'))!.init!.body as FormData
    expect(fd.get('entrance')).toBe('e1')
  })

  it('shows the server explanation when an earlier answer is still waiting', async () => {
    server(USER, (url) => url.endsWith('/buildings/b1/') ? { body: DETAIL }
      : url.endsWith('/contributions/') ? { status: 409, body: { error: { code: 'not_allowed', message: 'You already have answers for this place waiting for review.' } } } : undefined)
    renderRoute('/buildings/b1')
    await userEvent.click(await screen.findByRole('button', { name: 'Answer a few questions' }))
    await userEvent.click(within(screen.getByRole('group', { name: /working lift/ })).getByRole('radio', { name: 'No' }))
    await userEvent.click(screen.getByRole('button', { name: 'Send 1 answer' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('waiting for review')
  })
})

describe('On-site survey', () => {
  it('records checked details, a new entrance from GPS and a measured width', async () => {
    vi.stubGlobal('navigator', { ...navigator, onLine: true, geolocation: {
      getCurrentPosition: (ok: PositionCallback) => ok({ coords: { latitude: -1.28841, longitude: 36.82331, accuracy: 5 } } as GeolocationPosition) } })
    const calls = server(MOD, (url) => url.endsWith('/buildings/b1/') ? { body: DETAIL }
      : url.endsWith('/survey/') ? { status: 201, body: { verified: 4, entrances_added: 1, photos: 0 } } : undefined)
    renderRoute('/survey/b1')
    expect(await screen.findByRole('heading', { level: 1, name: 'Test General Hospital' })).toBeInTheDocument()
    await userEvent.click(within(screen.getByRole('group', { name: 'Working lift (if more than one floor)' })).getByRole('radio', { name: 'No' }))
    await userEvent.type(screen.getByLabelText('Add an entrance where you are standing'), 'Side ramp — Wabera St')
    await userEvent.click(screen.getByRole('button', { name: 'Add entrance here' }))
    const card = (await screen.findByRole('heading', { name: 'Side ramp — Wabera St (new)' })).closest('div')!
    await userEvent.click(within(within(card).getByRole('group', { name: 'Step-free' })).getByRole('radio', { name: 'Yes' }))
    await userEvent.type(within(card).getByLabelText(/Clear width/), '85')
    await userEvent.click(screen.getByRole('button', { name: 'Save survey (3 details)' }))
    expect(await screen.findByRole('heading', { name: 'Survey saved' })).toBeInTheDocument()

    const body = calls.find((c) => c.url.endsWith('/survey/'))!.init!.body as FormData
    const payload = JSON.parse(body.get('payload') as string)
    expect(payload.new_entrances).toEqual([{ name: 'Side ramp — Wabera St', lat: -1.28841, lng: 36.82331, is_main: false }])
    expect(payload.items).toEqual(expect.arrayContaining([
      { feature_type: 'elevator', value_state: 'no' },
      { feature_type: 'step_free_entrance', value_state: 'yes', entrance: 'new:0' },
      { feature_type: 'entrance_width', value_state: 'limited', entrance: 'new:0', numeric_value: '85', unit: 'cm' },
    ]))
  })

  it('lists buildings to survey and progress by area', async () => {
    server(MOD, (url) => {
      if (url.endsWith('/admin/data-quality/')) return { body: { areas: [{ area: { slug: 'nairobi-cbd', name: 'Nairobi CBD' }, buildings: 40,
        buildings_step_free_known: 10, buildings_with_checked_details: 4, details_total: 320, details_known: 80, details_checked: 30, contributions_pending: 2 }] } }
      if (url.includes('/admin/survey-queue/')) return { body: { count: 1, next: null, previous: null, results: [
        { id: 'b9', name: 'City Bank', category_label: 'Bank', address: 'Moi Avenue', area: 'Nairobi CBD', n_verified: 0, n_known: 1 }] } }
      if (url.endsWith('/coverage-areas/') || url.endsWith('/categories/')) return { body: [] }
      return undefined
    })
    renderRoute('/survey')
    const row = (await screen.findByRole('rowheader', { name: 'Nairobi CBD' })).closest('tr')!
    expect(within(row).getByText('10 (25%)')).toBeInTheDocument()
    expect(within(row).getByText('4 (10%)')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /City Bank/ })).toHaveAttribute('href', '/survey/b9')
  })

  it('is for moderators only', async () => {
    server(USER, () => undefined)
    renderRoute('/survey')
    expect(await screen.findByRole('heading', { name: 'Moderators only' })).toBeInTheDocument()
  })
})

describe('Reviewing visitor answers', () => {
  const C = { id: 'c1', status: 'pending', status_label: 'Waiting for review', building: { id: 'b1', name: 'Test General Hospital' },
    entrance: null, visited_on: '2026-11-28', note: 'Lift broken.', created_at: '2026-11-29T10:00:00Z', review_comment: '', reviewed_at: null,
    contributor: 'Amina', photos: [], answers: [
      { feature_type: 'elevator', label: 'Lift / elevator', value_state: 'no', accepted: null, current: { value_state: 'unknown', verification_status: 'unknown', source: 'osm' } },
      { feature_type: 'step_free_entrance', label: 'Step-free entrance', value_state: 'yes', accepted: null, current: { value_state: 'no', verification_status: 'verified', source: 'admin_survey' } },
    ] }

  it('accepts chosen answers and cannot override checked details', async () => {
    const calls = server(MOD, (url) => url.includes('/admin/contributions/?') ? { body: { results: [C], status_counts: { pending: 1, accepted: 0, rejected: 0 } } }
      : url.endsWith('/review/') ? { body: { ...C, status: 'accepted' } } : url.includes('/admin/reports/') ? { body: { count: 0, results: [], status_counts: {} } } : undefined)
    renderRoute('/moderation')
    await userEvent.click(await screen.findByRole('button', { name: 'Visitor answers about buildings' }))
    expect(await screen.findByText('Visitor says: No')).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: 'Accept: Step-free entrance' })).toBeDisabled()
    expect(screen.getByText(/Already checked on site/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Accept 1 answer' }))
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/review/'))).toBe(true))
    const body = JSON.parse(calls.find((c) => c.url.endsWith('/review/'))!.init!.body as string)
    expect(body).toEqual({ action: 'accept', comment: '', accept: ['elevator'] })
    act(() => {})
  })
})

describe('Quick answers, one question at a time', () => {
  const UNRATED = { ...DETAIL, access: { ...DETAIL.access, step_free_entrance: { value: 'unknown', verification: 'unknown' } } }

  it('asks only open questions and sends the answers given, skipping the rest', async () => {
    const calls = server(USER, (url) => url.endsWith('/buildings/b1/') ? { body: UNRATED }
      : url.endsWith('/contributions/') ? { status: 201, body: { id: 'c1' } } : undefined)
    renderRoute('/buildings/b1')
    expect(await screen.findByRole('heading', { name: '8 things nobody has checked yet' })).toBeInTheDocument()
    const group = () => screen.getByRole('group', { name: 'Your answer' })
    expect(screen.getByText('Can a wheelchair user get in without steps?')).toBeInTheDocument()
    await userEvent.click(within(group()).getByRole('button', { name: /Partly/ }))
    expect(screen.getByText('Is there a separate accessible entrance?')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Not sure, skip/ }))
    await userEvent.click(within(group()).getByRole('button', { name: /Yes/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Send 2 answers now' }))
    expect(await screen.findByText(/Your 2 answers will appear once a moderator/)).toBeInTheDocument()
    const fd = calls.find((c) => c.url.endsWith('/contributions/'))!.init!.body as FormData
    expect(JSON.parse(fd.get('answers') as string)).toEqual({ step_free_entrance: 'limited', ramp: 'yes' })
    expect(fd.get('note')).toBe('Quick answers')
  })

  it('sends visitors to sign in and back to the questions', async () => {
    mockFetch((url) => url.endsWith('/buildings/b1/') ? { body: UNRATED } : url.endsWith('/auth/refresh/') ? { status: 401, body: {} } : undefined)
    renderRoute('/buildings/b1')
    await userEvent.click(within(await screen.findByRole('group', { name: 'Your answer' })).getByRole('button', { name: /Yes/ }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('asks to confirm the way in when nothing is left unanswered', async () => {
    const types = ['step_free_entrance', 'alternative_entrance', 'ramp', 'elevator', 'internal_pathways',
      'accessible_toilet', 'accessible_seating', 'accessible_parking']
    server(USER, (url) => url.endsWith('/buildings/b1/')
      ? { body: { ...DETAIL, access: { ...DETAIL.access, step_free_entrance: { value: 'yes', verification: 'unverified' } },
          features: types.map((t) => feature(t, t, 'yes')) } } : undefined)
    renderRoute('/buildings/b1')
    expect(await screen.findByRole('heading', { name: 'Been here recently? Confirm or correct' })).toBeInTheDocument()
  })
})
