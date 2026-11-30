import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { act } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mockFetch, renderRoute } from '../test/utils'

type PickProps = { onPoint?: (lat: number, lng: number) => void; onVertex?: (lat: number, lng: number) => void; drawMode?: string; geometry?: unknown }
const pick: PickProps[] = []
vi.mock('../components/map/PickMap', () => ({
  PickMap: (p: PickProps) => { pick.push(p); return <div data-testid="pick-map" /> },
}))

const USER = { id: 'u1', email: 'amina@example.com', display_name: 'Amina', role: 'user', created_at: '2026-11-01T00:00:00Z' }
const MOD = { ...USER, id: 'm1', email: 'mod@example.com', display_name: 'Mod', role: 'moderator' }

function server(opts: { user?: typeof USER | null; extra?: (url: string, init?: RequestInit) => { status?: number; body?: unknown } | undefined } = {}) {
  const user = opts.user === undefined ? USER : opts.user
  if (user) localStorage.setItem('wrf.refresh', 'r1')
  return mockFetch((url) => {
    if (url.endsWith('/auth/refresh/')) return user ? { body: { access: 'a2', refresh: 'r2' } } : { status: 401, body: {} }
    if (url.endsWith('/auth/me/')) return user ? { body: user } : { status: 401, body: {} }
    if (url.endsWith('/coverage-areas/')) return { body: [] }
    return opts.extra?.(url)
  })
}

beforeEach(() => { localStorage.clear(); pick.length = 0 })

describe('sign in', () => {
  it('signs in and returns to the page that asked', async () => {
    const fetchFn = mockFetch((url) => {
      if (url.endsWith('/auth/login/')) return { body: { access: 'a1', refresh: 'r1' } }
      if (url.endsWith('/auth/me/')) return { body: USER }
      return undefined
    })
    renderRoute('/login?next=%2Fmy-reports')
    await userEvent.type(screen.getByLabelText('Email'), 'amina@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'Kilimanjaro-ramp-42')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'My reports' })).toBeInTheDocument()
    expect(localStorage.getItem('wrf.refresh')).toBe('r1')
    const me = fetchFn.mock.calls.find(([u]) => String(u).endsWith('/auth/me/'))!
    expect(((me[1] as RequestInit).headers as Record<string, string>).Authorization).toBe('Bearer a1')
  })

  it('never redirects outside the app after sign-in', async () => {
    mockFetch((url) => (url.endsWith('/auth/login/') ? { body: { access: 'a', refresh: 'r' } } : url.endsWith('/auth/me/') ? { body: USER } : undefined))
    renderRoute('/login?next=%2F%2Fevil.example')
    await userEvent.type(screen.getByLabelText('Email'), 'amina@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Amina' })).toBeInTheDocument() // /account
  })

  it('validates registration and shows server errors on the right field', async () => {
    mockFetch((url) => url.endsWith('/auth/register/')
      ? { status: 400, body: { error: { code: 'validation_error', message: 'Please check', details: { email: ['An account with this email already exists.'] } } } }
      : undefined)
    renderRoute('/register')
    await userEvent.type(screen.getByLabelText('Email'), 'amina@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'short')
    await userEvent.type(screen.getByLabelText('Repeat password'), 'different')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('Use at least 10 characters.')).toBeInTheDocument()
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()

    await userEvent.clear(screen.getByLabelText('Password'))
    await userEvent.type(screen.getByLabelText('Password'), 'Kilimanjaro-ramp-42')
    await userEvent.clear(screen.getByLabelText('Repeat password'))
    await userEvent.type(screen.getByLabelText('Repeat password'), 'Kilimanjaro-ramp-42')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('An account with this email already exists.')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
  })

  it('stays signed in across reloads using the refresh token, and signs out', async () => {
    const fetchFn = server({ extra: (url) => (url.endsWith('/auth/logout/') ? { status: 205 } : undefined) })
    renderRoute('/account')
    expect(await screen.findByRole('heading', { name: 'Amina' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /moderate reports/i })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /sign out/i }))
    await waitFor(() => expect(localStorage.getItem('wrf.refresh')).toBeNull())
    expect(fetchFn.mock.calls.some(([u]) => String(u).endsWith('/auth/logout/'))).toBe(true)
  })
})

describe('report a barrier', () => {
  it('walks through the four steps and sends a multipart report with a photo', async () => {
    let sent: FormData | null = null
    const fetchFn = server({ extra: (url) => (url.endsWith('/barriers/') ? { status: 201, body: {
      id: 'r1', reference: 'BR-ABC234', status: 'pending', duplicate_submission: false, possible_duplicate: null } } : undefined) })
    fetchFn.mockImplementationOnce(fetchFn.getMockImplementation()!)
    renderRoute('/report')
    expect(await screen.findByRole('heading', { name: 'Where is it?' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Next: what is it?' })).toBeDisabled()
    act(() => pick.at(-1)!.onPoint!(-1.28801, 36.823))
    await userEvent.click(screen.getByRole('button', { name: 'Next: what is it?' }))

    await userEvent.click(screen.getByRole('radio', { name: /Broken ramp/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Next: details' }))

    await userEvent.click(screen.getByRole('button', { name: 'Next: check' }))
    expect(await screen.findByText('Describe the barrier in at least 10 characters.')).toBeInTheDocument()
    expect(screen.getByText('Choose whether it is temporary or permanent.')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('What is the problem?'), 'Ramp at the side gate has a 10 cm drop.')
    await userEvent.click(screen.getByRole('radio', { name: /Permanent/ }))
    const photo = new File([new Uint8Array([0xff, 0xd8, 0xff])], 'ramp.jpg', { type: 'image/jpeg' })
    vi.stubGlobal('URL', { ...URL, createObjectURL: () => 'blob:preview', revokeObjectURL: () => {} })
    await userEvent.upload(screen.getByLabelText(/add photo/i), photo)
    expect(screen.getByRole('img', { name: 'Photo 1 to upload' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Next: check' }))

    expect(screen.getByRole('heading', { name: 'Check and send' })).toBeInTheDocument()
    expect(screen.getByText('1 attached')).toBeInTheDocument()
    fetchFn.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/barriers/')) {
        sent = init?.body as FormData
        return new Response(JSON.stringify({ id: 'r1', reference: 'BR-ABC234', status: 'pending', duplicate_submission: false, possible_duplicate: null }), { status: 201 })
      }
      return new Response(JSON.stringify(url.endsWith('/auth/me/') ? USER : { access: 'a', refresh: 'r' }), { status: 200 })
    })
    await userEvent.click(screen.getByRole('button', { name: 'Send report' }))
    expect(await screen.findByRole('heading', { name: 'Thank you — report sent' })).toBeInTheDocument()
    expect(screen.getByText('BR-ABC234')).toBeInTheDocument()
    expect(sent).toBeInstanceOf(FormData)
    const fd = sent as unknown as FormData
    expect(fd.get('category')).toBe('broken_ramp')
    expect(fd.get('lat')).toBe('-1.288010')
    expect(fd.get('permanence')).toBe('permanent')
    expect((fd.get('photos') as File).name).toBe('ramp.jpg')
    expect(fd.get('client_submission_id')).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('re-sends with the same submission id after a failure, so no duplicates', async () => {
    const ids: string[] = []
    let fail = true
    const origFetch = server({ extra: (url) => url.endsWith('/barriers/') ? (fail ? { status: 503, body: { error: { code: 'storage_unavailable', message: 'Photo storage is unreachable.' } } }
      : { status: 201, body: { id: 'r1', reference: 'BR-XYZ789', status: 'pending' } }) : undefined })
    const impl = origFetch.getMockImplementation()!
    origFetch.mockImplementation(async (input, init) => {
      if (String(input).endsWith('/barriers/')) ids.push((init!.body as FormData).get('client_submission_id') as string)
      return impl(input, init)
    })
    renderRoute('/report?at=-1.28801,36.823')
    await userEvent.click(await screen.findByRole('button', { name: 'Next: what is it?' }))
    await userEvent.click(screen.getByRole('radio', { name: /Stairs/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Next: details' }))
    await userEvent.type(screen.getByLabelText('What is the problem?'), 'Five steps, no ramp at the entrance.')
    await userEvent.click(screen.getByRole('radio', { name: /Permanent/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Next: check' }))
    await userEvent.click(screen.getByRole('button', { name: 'Send report' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Photo storage is unreachable.')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Send report' }))
    expect(await screen.findByText('BR-XYZ789')).toBeInTheDocument()
    expect(ids).toHaveLength(2)
    expect(ids[0]).toBe(ids[1])
  })
})

describe('my reports', () => {
  it('shows status, moderator feedback and history in words', async () => {
    server({ extra: (url) => url.endsWith('/my-reports/') ? { body: { count: 2, next: null, previous: null, results: [
      { id: '1', reference: 'BR-AAA222', category: 'stairs', category_label: 'Stairs', description: 'Steps', permanence: 'permanent',
        observed_on: '2026-11-28', expires_at: null, location: { lat: 0, lng: 0 }, geometry: null, avoid_buffer_m: 8, photos: [],
        status: 'rejected', status_label: 'Rejected', is_active: false, moderator_comment: 'Photo shows a different street.',
        resolved_at: null, created_at: '2026-11-28T10:00:00Z', history: [{ from_status: '', to_status: 'pending', comment: '', at: '2026-11-28T10:00:00Z' },
          { from_status: 'pending', to_status: 'rejected', comment: 'Photo shows a different street.', at: '2026-11-29T10:00:00Z' }] },
      { id: '2', reference: 'BR-BBB333', category: 'construction', category_label: 'Construction', description: 'Works', permanence: 'temporary',
        observed_on: '2026-11-28', expires_at: '2026-12-10T00:00:00Z', location: { lat: 0, lng: 0 }, geometry: null, avoid_buffer_m: 25,
        photos: [{ id: 'p', url: 'http://x/media/p/?sig=s', width: 10, height: 10 }], status: 'approved', status_label: 'Approved',
        is_active: true, moderator_comment: '', resolved_at: null, created_at: '2026-11-28T10:00:00Z', history: [] },
    ] } } : undefined })
    renderRoute('/my-reports')
    const rejected = (await screen.findByText('BR-AAA222')).closest('li')!
    expect(within(rejected).getByText('Not approved')).toBeInTheDocument()
    expect(within(rejected).getByText(/Photo shows a different street\./, { selector: 'p' })).toBeInTheDocument()
    const approved = screen.getByText('BR-BBB333').closest('li')!
    expect(within(approved).getByText('Approved — routes avoid it')).toBeInTheDocument()
    expect(within(approved).getByRole('img', { name: 'Photo 1 of report BR-BBB333' })).toHaveAttribute('src', 'http://x/media/p/?sig=s')
  })
})

describe('moderation', () => {
  const ITEM = { id: 'r1', reference: 'BR-ABC234', category: 'construction', category_label: 'Construction', status: 'pending',
    status_label: 'Pending review', is_active: false, description: 'Road works block the pavement.', permanence: 'temporary',
    observed_on: '2026-11-29', created_at: '2026-11-29T08:00:00Z', location: { lat: -1.288, lng: 36.823 }, reporter: 'Amina',
    photo_count: 0, possible_duplicate: { id: 'r0', reference: 'BR-OLD111', status: 'approved' } }
  const DETAIL = { ...ITEM, geometry: null, avoid_buffer_m: 25, expires_at: null, moderator_comment: '', moderated_at: null,
    resolved_at: null, history: [], photos: [] }

  it('is only for moderators', async () => {
    server()
    renderRoute('/moderation')
    expect(await screen.findByRole('heading', { name: 'Moderators only' })).toBeInTheDocument()
  })

  it('reviews a report, draws an area and approves it', async () => {
    const patches: Record<string, unknown>[] = []
    const fetchFn = server({ user: MOD, extra: (url) => {
      if (url.includes('/admin/reports/?')) return { body: { count: 1, next: null, previous: null, results: [ITEM],
        status_counts: { pending: 1, approved: 3, rejected: 0, resolved: 2 } } }
      if (url.endsWith('/admin/reports/r1/')) return { body: DETAIL }
      if (url.endsWith('/moderate/')) return { body: { ...DETAIL, status: 'approved' } }
      return undefined
    } })
    const impl = fetchFn.getMockImplementation()!
    fetchFn.mockImplementation(async (input, init) => {
      if (String(input).endsWith('/moderate/')) patches.push(JSON.parse(init!.body as string))
      return impl(input, init)
    })
    renderRoute('/moderation')
    expect(await screen.findByRole('tab', { name: 'To review (1)' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Active (3)' })).toBeInTheDocument()
    await userEvent.click(await screen.findByRole('button', { name: /BR-ABC234/ }))
    expect(await screen.findByText(/Possible duplicate of BR-OLD111/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    // server would refuse without a reason; here we only check the request carries the comment field
    await userEvent.click(screen.getByRole('button', { name: 'Draw a line' }))
    act(() => pick.at(-1)!.onVertex!(-1.288, 36.8228))
    expect(screen.getByRole('button', { name: 'Approve' })).toBeDisabled() // a line needs 2 points
    act(() => pick.at(-1)!.onVertex!(-1.288, 36.8232))
    await userEvent.type(screen.getByLabelText(/Note to the reporter/), 'Checked on site')
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(patches.at(-1)?.action).toBe('approve'))
    expect(patches.at(-1)).toMatchObject({ comment: 'Checked on site', avoid_buffer_m: 25, permanence: 'temporary',
      affected_geometry: { type: 'LineString', coordinates: [[36.8228, -1.288], [36.8232, -1.288]] } })
    expect(patches[0]).toMatchObject({ action: 'reject', comment: '' })
  })
})
