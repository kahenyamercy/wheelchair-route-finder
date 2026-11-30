import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CircleAlert, CircleCheck, Crosshair, DoorOpen, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AnswerChoice, PhotoPicker, type Answer } from '../components/DataInputs'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useBuilding, useCategories, type Page } from '../lib/buildings'
import { GeoError, getCurrentPosition } from '../lib/geolocation'
import { useCoverageAreas } from '../lib/queries'
import { RequireModerator } from './AccountPage'

interface QueueItem { id: string; name: string; category_label: string; address: string; area: string | null; n_verified: number; n_known: number }
interface AreaQuality {
  area: { slug: string; name: string }
  buildings: number; buildings_step_free_known: number; buildings_with_checked_details: number
  details_total: number; details_known: number; details_checked: number; contributions_pending: number
}

const pct = (a: number, b: number) => (b ? Math.round((100 * a) / b) : 0)

export function SurveyListPage() {
  return <RequireModerator><SurveyList /></RequireModerator>
}

function SurveyList() {
  const { authFetch } = useAuth()
  const areas = useCoverageAreas()
  const cats = useCategories()
  const [area, setArea] = useState('')
  const [category, setCategory] = useState('')
  const [q, setQ] = useState('')
  const quality = useQuery({ queryKey: ['data-quality'], queryFn: () => authFetch<{ areas: AreaQuality[] }>('/admin/data-quality/') })
  const qs = new URLSearchParams({ ...(area && { area }), ...(category && { category }), ...(q && { q }) })
  const queue = useQuery({ queryKey: ['survey-queue', area, category, q], queryFn: () => authFetch<Page<QueueItem>>(`/admin/survey-queue/?${qs}`) })

  return (
    <div className="mx-auto w-full max-w-4xl px-4 py-6 lg:py-10">
      <p className="eyebrow">On-site survey</p>
      <h1 className="mt-2 text-4xl">What to survey next</h1>
      <p className="mt-2 text-neutral-700">Important public buildings with the fewest checked details come first.</p>

      <section aria-labelledby="quality-title" className="mt-6">
        <h2 id="quality-title" className="text-2xl">Progress by area</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-[15px]">
            <thead className="text-sm text-neutral-600">
              <tr><th className="py-2 font-semibold">Area</th><th className="font-semibold">Buildings</th>
                <th className="font-semibold">Step-free entrance known</th><th className="font-semibold">Checked on site</th>
                <th className="font-semibold">Details recorded</th><th className="font-semibold">Visitor answers to review</th></tr>
            </thead>
            <tbody className="divide-y divide-neutral-200">
              {quality.data?.areas.map((r) => (
                <tr key={r.area.slug}>
                  <th scope="row" className="py-2 font-medium">{r.area.name}</th>
                  <td>{r.buildings}</td>
                  <td>{r.buildings_step_free_known} ({pct(r.buildings_step_free_known, r.buildings)}%)</td>
                  <td>{r.buildings_with_checked_details} ({pct(r.buildings_with_checked_details, r.buildings)}%)</td>
                  <td>{pct(r.details_known, r.details_total)}%</td>
                  <td>{r.contributions_pending}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-1 text-xs text-neutral-600">Demo records are excluded. Use these figures for “before” and “after” in your evaluation.</p>
      </section>

      <section aria-labelledby="queue-title" className="mt-8">
        <h2 id="queue-title" className="text-2xl">Buildings to survey</h2>
        <div className="mt-3 grid gap-2 sm:grid-cols-3">
          <label className="sr-only" htmlFor="sv-q">Search</label>
          <input id="sv-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name" className="h-11 rounded-lg border border-neutral-300 px-3" />
          <label className="sr-only" htmlFor="sv-area">Area</label>
          <select id="sv-area" value={area} onChange={(e) => setArea(e.target.value)} className="h-11 rounded-lg border border-neutral-300 px-2">
            <option value="">All areas</option>
            {areas.data?.map((a) => <option key={a.slug} value={a.slug}>{a.name}</option>)}
          </select>
          <label className="sr-only" htmlFor="sv-cat">Type</label>
          <select id="sv-cat" value={category} onChange={(e) => setCategory(e.target.value)} className="h-11 rounded-lg border border-neutral-300 px-2">
            <option value="">Priority types</option>
            {cats.data?.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>
        {queue.isError && <p role="alert" className="mt-3 text-danger">Could not load the list.</p>}
        {queue.data?.results.length === 0 && <p className="mt-3 text-neutral-700">No buildings match. Have you run the OpenStreetMap import?</p>}
        <ol className="mt-3 grid grid-cols-1 gap-2">
          {queue.data?.results.map((b) => (
            <li key={b.id}>
              <Link to={`/survey/${b.id}`} className="card flex items-center justify-between gap-3 p-4 no-underline hover:bg-brand-50">
                <span className="min-w-0">
                  <span className="block font-semibold">{b.name}</span>
                  <span className="block truncate text-sm text-neutral-600">{b.category_label}{b.area ? ` · ${b.area}` : ''}{b.address ? ` · ${b.address}` : ''}</span>
                </span>
                <span className="shrink-0 text-right text-sm text-neutral-700">{b.n_verified} checked<br />{b.n_known} recorded</span>
              </Link>
            </li>
          ))}
        </ol>
        {queue.data && queue.data.count > queue.data.results.length && <p className="mt-2 text-sm text-neutral-600">Showing {queue.data.results.length} of {queue.data.count}. Filter to narrow down.</p>}
      </section>
    </div>
  )
}

// --------------------------------------------------------------------------- survey form
const BUILDING_ITEMS = [
  { type: 'step_free_entrance', label: 'Step-free way in (any entrance)' },
  { type: 'alternative_entrance', label: 'Separate accessible entrance' },
  { type: 'ramp', label: 'Ramp' },
  { type: 'ramp_condition', label: 'Ramp in good condition', hint: 'Firm, not too steep, no lip at the ends' },
  { type: 'elevator', label: 'Working lift (if more than one floor)' },
  { type: 'internal_pathways', label: 'Wide, step-free corridors inside' },
  { type: 'accessible_toilet', label: 'Accessible toilet' },
  { type: 'accessible_seating', label: 'Accessible seating / waiting space' },
  { type: 'accessible_parking', label: 'Accessible parking' },
] as const
const ENTRANCE_ITEMS = [
  { type: 'step_free_entrance', label: 'Step-free' },
  { type: 'ramp', label: 'Ramp' },
  { type: 'door_type', label: 'Door easy to open', hint: 'Automatic, or light and wide enough' },
] as const

type Values = Record<string, Answer>

export function SurveyFormPage() {
  return <RequireModerator><SurveyForm /></RequireModerator>
}

function SurveyForm() {
  const { id } = useParams()
  const { authFetch } = useAuth()
  const client = useQueryClient()
  const b = useBuilding(id)
  const [building, setBuilding] = useState<Values>({})
  const [entr, setEntr] = useState<Record<string, Values>>({})     // key: entrance id or "new:i"
  const [widths, setWidths] = useState<Record<string, string>>({}) // cm
  const [doorText, setDoorText] = useState<Record<string, string>>({})
  const [newEntrances, setNewEntrances] = useState<{ name: string; lat: number; lng: number; is_main: boolean }[]>([])
  const [newName, setNewName] = useState('')
  const [geo, setGeo] = useState<{ busy: boolean; error?: string }>({ busy: false })
  const [note, setNote] = useState('')
  const [photos, setPhotos] = useState<File[]>([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<{ verified: number; entrances_added: number; photos: number } | null>(null)

  if (b.isPending) return <p role="status" className="px-4 py-10">Loading…</p>
  if (!b.data) return <p role="alert" className="px-4 py-10 text-danger">Building not found.</p>
  const bd = b.data

  async function addEntranceHere() {
    if (!newName.trim()) { setGeo({ busy: false, error: 'Give the entrance a name first, e.g. “Main gate — Moi Avenue”.' }); return }
    setGeo({ busy: true })
    try {
      const f = await getCurrentPosition()
      setNewEntrances([...newEntrances, { name: newName.trim(), lat: +f.lat.toFixed(6), lng: +f.lng.toFixed(6),
        is_main: bd.entrances.length === 0 && newEntrances.length === 0 }])
      setNewName('')
      setGeo({ busy: false })
    } catch (err) {
      setGeo({ busy: false, error: err instanceof GeoError ? err.message : 'Could not find your location.' })
    }
  }

  const entranceKeys = [...bd.entrances.map((e) => ({ key: e.id, name: e.name })), ...newEntrances.map((e, i) => ({ key: `new:${i}`, name: `${e.name} (new)` }))]

  function items() {
    const out: Record<string, unknown>[] = []
    for (const [t, v] of Object.entries(building)) if (v) out.push({ feature_type: t, value_state: v })
    for (const { key } of entranceKeys) {
      for (const [t, v] of Object.entries(entr[key] ?? {})) {
        if (!v) continue
        out.push({ feature_type: t, value_state: v, entrance: key, ...(t === 'door_type' && doorText[key] ? { text_value: doorText[key] } : {}) })
      }
      const w = widths[key]
      if (w) out.push({ feature_type: 'entrance_width', value_state: Number(w) >= 90 ? 'yes' : Number(w) >= 80 ? 'limited' : 'no', entrance: key, numeric_value: w, unit: 'cm' })
    }
    return out
  }

  async function save() {
    const list = items()
    if (!list.length && !newEntrances.length) { setError('Record at least one detail.'); return }
    const body = new FormData()
    body.set('payload', JSON.stringify({ items: list, new_entrances: newEntrances, note: note.trim() }))
    photos.forEach((p) => body.append('photos', p))
    setSaving(true)
    setError(null)
    try {
      setDone(await authFetch(`/buildings/${bd.id}/survey/`, { method: 'POST', body, timeoutMs: 60_000 }))
      client.invalidateQueries({ queryKey: ['building', bd.id] })
      client.invalidateQueries({ queryKey: ['survey-queue'] })
      client.invalidateQueries({ queryKey: ['data-quality'] })
    } catch (err) {
      setError(err instanceof ApiError ? (err.details ? `${err.message} ${JSON.stringify(err.details)}` : err.message) : 'Saving failed.')
    } finally {
      setSaving(false)
    }
  }

  if (done) {
    return (
      <div className="mx-auto w-full max-w-2xl px-4 py-10">
        <CircleCheck className="size-12 text-success" aria-hidden="true" />
        <h1 className="mt-3 text-4xl">Survey saved</h1>
        <p className="mt-3 text-lg">{done.verified} details marked “Checked on site”{done.entrances_added ? `, ${done.entrances_added} entrance(s) added` : ''}{done.photos ? `, ${done.photos} photo(s)` : ''}.</p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to={`/buildings/${bd.id}`} className="btn-primary">See the building page</Link>
          <Link to="/survey" className="btn-secondary">Next building</Link>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-6">
      <Link to="/survey" className="inline-flex min-h-11 items-center gap-2 font-medium text-brand-700"><ArrowLeft className="size-4" aria-hidden="true" /> Survey list</Link>
      <p className="eyebrow mt-3">On-site survey · {bd.category_label}</p>
      <h1 className="mt-2 text-3xl">{bd.name}</h1>
      <p className="mt-2 rounded-lg bg-info-50 p-3 text-sm text-info-800">
        Only record what you can see or test yourself today. Leave “Not checked” for anything you could not check — it stays as it is.
      </p>

      <section aria-labelledby="sv-building" className="mt-6">
        <h2 id="sv-building" className="text-2xl">Whole building</h2>
        <div className="card mt-2 divide-y divide-neutral-200 px-4">
          {BUILDING_ITEMS.map((it) => (
            <AnswerChoice key={it.type} label={it.label} hint={'hint' in it ? it.hint : undefined} skipLabel="Not checked"
              value={building[it.type] ?? ''} onChange={(v) => setBuilding({ ...building, [it.type]: v })} />
          ))}
        </div>
      </section>

      <section aria-labelledby="sv-entrances" className="mt-8">
        <h2 id="sv-entrances" className="text-2xl">Entrances</h2>
        <div className="card mt-2 grid gap-2 p-4">
          <label htmlFor="new-entrance" className="text-sm font-semibold">Add an entrance where you are standing</label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input id="new-entrance" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="e.g. Main gate — Moi Avenue"
              className="h-12 min-w-0 flex-1 rounded-lg border border-neutral-300 px-3" />
            <button type="button" onClick={addEntranceHere} className="btn-secondary shrink-0" disabled={geo.busy}>
              {geo.busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden="true" /> : <Crosshair className="size-5" aria-hidden="true" />}
              Add entrance here
            </button>
          </div>
          {geo.error && <p role="alert" className="text-sm text-danger">{geo.error}</p>}
        </div>
        {entranceKeys.length === 0 && <p className="mt-3 text-neutral-700">No entrances recorded yet. Add one above while standing at it.</p>}
        {entranceKeys.map(({ key, name }) => (
          <div key={key} className="card mt-3 px-4 pb-3">
            <h3 className="flex items-center gap-2 pt-3 text-lg"><DoorOpen className="size-5 text-brand-700" aria-hidden="true" />{name}</h3>
            <div className="divide-y divide-neutral-200">
              {ENTRANCE_ITEMS.map((it) => (
                <AnswerChoice key={it.type} label={it.label} hint={'hint' in it ? it.hint : undefined} skipLabel="Not checked"
                  value={entr[key]?.[it.type] ?? ''} onChange={(v) => setEntr({ ...entr, [key]: { ...entr[key], [it.type]: v } })} />
              ))}
            </div>
            {entr[key]?.door_type && (
              <input aria-label={`Door details for ${name}`} value={doorText[key] ?? ''} onChange={(e) => setDoorText({ ...doorText, [key]: e.target.value })}
                placeholder="Door details, e.g. automatic sliding, push button" className="mt-1 h-11 w-full rounded-lg border border-neutral-300 px-3" />
            )}
            <label className="mt-3 grid gap-1 text-sm font-semibold">Clear width of the doorway (cm), if measured
              <input type="number" inputMode="numeric" min={30} max={400} value={widths[key] ?? ''} onChange={(e) => setWidths({ ...widths, [key]: e.target.value })}
                className="h-12 w-40 rounded-lg border border-neutral-300 px-3 font-normal" />
            </label>
            <p className="mt-1 text-xs text-neutral-600">90 cm or more is recorded as “Yes”, 80–89 cm as “Partly”, less than 80 cm as “No”.</p>
          </div>
        ))}
      </section>

      <section className="mt-8 grid gap-4">
        <div>
          <label htmlFor="sv-note" className="mb-1 block text-sm font-semibold">Survey notes (optional)</label>
          <textarea id="sv-note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000}
            placeholder="e.g. Lift out of service on 2nd floor; security will open the side gate on request." className="w-full rounded-lg border border-neutral-300 p-3" />
        </div>
        <PhotoPicker photos={photos} onChange={setPhotos} hint="Survey photos are shown on the building page. Avoid people’s faces." />
        {error && <p role="alert" className="flex gap-2 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]"><CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />{error}</p>}
        <button type="button" className="btn-primary w-full" onClick={save} disabled={saving}>{saving ? 'Saving…' : `Save survey (${items().length} details)`}</button>
      </section>
    </div>
  )
}
