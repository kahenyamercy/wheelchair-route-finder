import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Geometry } from 'geojson'
import { CircleAlert, Copy } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ContributionReview } from '../components/ContributionReview'
import { PickMap, type DrawMode } from '../components/map/PickMap'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { CATEGORIES, type BarrierStatus, type ModerationDetail, type ModerationItem } from '../lib/barriers'
import { formatDate, type Page } from '../lib/buildings'
import { RequireModerator } from './AccountPage'
import { StatusBadge } from './MyReportsPage'

const TABS: BarrierStatus[] = ['pending', 'approved', 'rejected', 'resolved']
const TAB_LABEL: Record<BarrierStatus, string> = { pending: 'To review', approved: 'Active', rejected: 'Rejected', resolved: 'Resolved' }

export function ModerationPage() {
  return <RequireModerator><ModerationHub /></RequireModerator>
}

function ModerationHub() {
  const [view, setView] = useState<'barriers' | 'answers'>('barriers')
  return (
    <div className="flex flex-1 flex-col">
      <div className="mx-auto mt-5 flex w-full max-w-[1440px] flex-wrap items-center gap-2 px-4 lg:px-6" role="group" aria-label="What to moderate">
        {([['barriers', 'Barrier reports'], ['answers', 'Visitor answers about buildings']] as const).map(([v, l]) => (
          <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
            className={`min-h-11 rounded-lg border px-4 font-medium ${view === v ? 'border-brand-700 bg-brand-50 text-brand-800' : 'border-neutral-300 bg-white'}`}>{l}</button>
        ))}
        <Link to="/survey" className="ml-auto min-h-11 content-center font-medium text-brand-700 underline">On-site survey →</Link>
      </div>
      {view === 'barriers' ? <Moderation /> : <div className="px-4 py-6"><ContributionReview /></div>}
    </div>
  )
}

function Moderation() {
  const { authFetch } = useAuth()
  const [tab, setTab] = useState<BarrierStatus>('pending')
  const [category, setCategory] = useState('')
  const [q, setQ] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const qs = new URLSearchParams({ status: tab, ...(category && { category }), ...(q && { q }) })
  const list = useQuery({
    queryKey: ['moderation', tab, category, q],
    queryFn: () => authFetch<Page<ModerationItem> & { status_counts: Record<BarrierStatus, number> }>(`/admin/reports/?${qs}`),
    placeholderData: keepPreviousData,
  })

  return (
    <div className="mx-auto grid w-full max-w-[1440px] gap-6 px-4 py-6 lg:grid-cols-[minmax(320px,420px)_1fr] lg:px-6">
      <section aria-labelledby="mod-title" className="min-w-0">
        <p className="eyebrow">Moderation</p>
        <h1 id="mod-title" className="mt-2 text-3xl">Barrier reports</h1>
        <div role="tablist" aria-label="Report status" className="mt-4 flex flex-wrap gap-2">
          {TABS.map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} type="button" onClick={() => { setTab(t); setSelected(null) }}
              className={`min-h-11 rounded-full border px-4 text-[15px] ${tab === t ? 'border-brand-600 bg-brand-600 text-white' : 'border-neutral-300 bg-white'}`}>
              {TAB_LABEL[t]} ({list.data?.status_counts?.[t] ?? '…'})
            </button>
          ))}
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2">
          <label className="sr-only" htmlFor="mod-q">Search reference or text</label>
          <input id="mod-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search BR-… or text"
            className="h-11 rounded-lg border border-neutral-300 px-3" />
          <label className="sr-only" htmlFor="mod-cat">Category</label>
          <select id="mod-cat" value={category} onChange={(e) => setCategory(e.target.value)} className="h-11 rounded-lg border border-neutral-300 px-2">
            <option value="">All types</option>
            {CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </div>
        {list.isError && <p role="alert" className="mt-4 text-danger">{list.error instanceof ApiError ? list.error.message : 'Could not load reports.'}</p>}
        {list.data && list.data.results.length === 0 && <p className="mt-4 text-neutral-700">Nothing here.</p>}
        <ul className="mt-4 grid grid-cols-1 gap-2">
          {list.data?.results.map((r) => (
            <li key={r.id}>
              <button type="button" onClick={() => setSelected(r.id)} aria-current={selected === r.id}
                className={`card w-full p-3 text-left ${selected === r.id ? 'border-brand-600 bg-brand-50' : 'hover:bg-neutral-50'}`}>
                <span className="flex justify-between gap-2">
                  <span className="font-semibold">{r.category_label}</span>
                  <span className="font-mono text-xs text-neutral-600">{r.reference}</span>
                </span>
                <span className="mt-1 block truncate text-sm text-neutral-700">{r.description}</span>
                <span className="mt-1 block text-xs text-neutral-600">
                  {formatDate(r.created_at)} · {r.reporter} · {r.photo_count} photo{r.photo_count === 1 ? '' : 's'}
                  {r.possible_duplicate && <span className="ml-1 font-semibold text-accent-700">· possible duplicate</span>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section aria-label="Report detail" className="min-w-0">
        {selected ? <ReportReview id={selected} onDone={() => setSelected(null)} /> : (
          <p className="card p-6 text-neutral-700">Choose a report to review it.</p>
        )}
      </section>
    </div>
  )
}

function toGeometry(mode: DrawMode, v: [number, number][]): Geometry | null {
  if (mode === 'line' && v.length >= 2) return { type: 'LineString', coordinates: v.map(([lat, lng]) => [lng, lat]) }
  if (mode === 'polygon' && v.length >= 3) {
    const ring = v.map(([lat, lng]) => [lng, lat])
    return { type: 'Polygon', coordinates: [[...ring, ring[0]]] }
  }
  return null
}

function ReportReview({ id, onDone }: { id: string; onDone: () => void }) {
  const { authFetch } = useAuth()
  const client = useQueryClient()
  const detail = useQuery({ queryKey: ['moderation-detail', id], queryFn: () => authFetch<ModerationDetail>(`/admin/reports/${id}/`) })
  const r = detail.data
  const [comment, setComment] = useState('')
  const [buffer, setBuffer] = useState(8)
  const [permanence, setPermanence] = useState<'temporary' | 'permanent'>('permanent')
  const [expires, setExpires] = useState('')
  const [mode, setMode] = useState<DrawMode>('none')
  const [vertices, setVertices] = useState<[number, number][]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!r) return
    setBuffer(r.avoid_buffer_m); setPermanence(r.permanence); setComment(''); setVertices([]); setMode('none'); setError(null)
    setExpires(r.expires_at ? r.expires_at.slice(0, 10) : '')
  }, [r])

  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body: Record<string, unknown> }) =>
      authFetch<ModerationDetail>(path, { method: 'PATCH', body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['moderation'] })
      client.invalidateQueries({ queryKey: ['moderation-detail', id] })
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : 'Action failed.'),
  })

  if (detail.isPending) return <p role="status" className="card p-6">Loading…</p>
  if (!r) return <p role="alert" className="card p-6 text-danger">Could not load this report.</p>

  const drawn = toGeometry(mode, vertices)
  const edits = {
    avoid_buffer_m: buffer, permanence,
    ...(mode !== 'none' ? { affected_geometry: drawn } : {}),
    expires_at: permanence === 'temporary' && expires ? new Date(`${expires}T23:59:00`).toISOString() : null,
  }
  const run = (action: string, extra: Record<string, unknown> = {}) => {
    setError(null)
    act.mutate({ path: `/admin/barriers/${id}/moderate/`, body: { action, comment, ...extra } })
  }

  return (
    <article className="card grid gap-5 p-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono text-sm text-neutral-600">{r.reference}</p>
          <h2 className="text-2xl">{r.category_label}</h2>
          <p className="text-sm text-neutral-600">Sent {formatDate(r.created_at)} by {r.reporter} · seen {formatDate(r.observed_on)} · {r.permanence}</p>
        </div>
        <StatusBadge status={r.status} expired={r.status === 'approved' && !r.is_active} />
      </header>

      {r.possible_duplicate && (
        <p className="flex gap-2 rounded-lg bg-accent-50 p-3 text-accent-700">
          <Copy className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
          Possible duplicate of {r.possible_duplicate.reference} ({r.possible_duplicate.status}), reported within 25 m.
        </p>
      )}
      <p className="whitespace-pre-wrap text-neutral-900">{r.description}</p>

      {r.photos.length > 0 ? (
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {r.photos.map((p, i) => (
            <li key={p.id}><a href={p.url} target="_blank" rel="noopener noreferrer">
              <img src={p.url} alt={`Evidence photo ${i + 1}`} className="aspect-square w-full rounded-lg object-cover" />
            </a></li>
          ))}
        </ul>
      ) : <p className="text-sm text-neutral-600">No photos.</p>}

      <div className="h-72 overflow-hidden rounded-[var(--radius-card)] border border-neutral-200">
        <PickMap point={r.location} geometry={mode === 'none' ? r.geometry : drawn} bufferM={mode === 'none' && !r.geometry ? buffer : undefined}
          drawMode={mode} vertices={vertices} onVertex={(lat, lng) => setVertices([...vertices, [lat, lng]])}
          label="Reported location and affected area" zoom={18} />
      </div>

      {(r.status === 'pending' || r.status === 'approved') && (
        <fieldset className="grid gap-3">
          <legend className="mb-1 text-lg font-serif">Area to avoid</legend>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Shape">
            {([['none', r.geometry ? 'Keep current' : 'Circle around point'], ['line', 'Draw a line'], ['polygon', 'Draw an area']] as const).map(([m, l]) => (
              <button key={m} type="button" aria-pressed={mode === m} onClick={() => { setMode(m); setVertices([]) }}
                className={`min-h-11 rounded-full border px-4 text-[15px] ${mode === m ? 'border-brand-600 bg-brand-50 font-semibold' : 'border-neutral-300'}`}>{l}</button>
            ))}
            {mode !== 'none' && <button type="button" onClick={() => setVertices([])} className="min-h-11 px-3 text-[15px] underline">Clear</button>}
          </div>
          {mode !== 'none' && <p className="text-sm text-neutral-700">Tap the map to add points ({vertices.length} so far{mode === 'line' ? ', need 2+' : ', need 3+'}).</p>}
          <label className="grid gap-1 text-sm font-semibold">
            Avoidance distance: {buffer} m
            <input type="range" min={1} max={50} value={buffer} onChange={(e) => setBuffer(Number(e.target.value))} className="accent-brand-600" />
          </label>
          <div className="flex flex-wrap items-end gap-4">
            <label className="grid gap-1 text-sm font-semibold">Type
              <select value={permanence} onChange={(e) => setPermanence(e.target.value as 'temporary' | 'permanent')} className="h-11 rounded-lg border border-neutral-300 px-2 font-normal">
                <option value="permanent">Permanent</option><option value="temporary">Temporary</option>
              </select>
            </label>
            {permanence === 'temporary' && (
              <label className="grid gap-1 text-sm font-semibold">Stops applying after (optional)
                <input type="date" value={expires} min={new Date().toLocaleDateString('en-CA')} onChange={(e) => setExpires(e.target.value)}
                  className="h-11 rounded-lg border border-neutral-300 px-2 font-normal" />
              </label>
            )}
          </div>
        </fieldset>
      )}

      {r.status !== 'rejected' && r.status !== 'resolved' && (
        <div>
          <label htmlFor="mod-comment" className="mb-1 block text-sm font-semibold">Note to the reporter {r.status === 'pending' && '(required to reject)'}</label>
          <textarea id="mod-comment" rows={2} value={comment} onChange={(e) => setComment(e.target.value)} className="w-full rounded-lg border border-neutral-300 p-3" />
        </div>
      )}

      {error && <p role="alert" className="flex gap-2 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]"><CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />{error}</p>}

      <div className="flex flex-wrap gap-3">
        {r.status === 'pending' && (
          <>
            <button type="button" className="btn-primary" disabled={act.isPending || (mode !== 'none' && !drawn)} onClick={() => run('approve', edits)}>Approve</button>
            <button type="button" className="btn-secondary" disabled={act.isPending} onClick={() => run('reject')}>Reject</button>
          </>
        )}
        {r.status === 'approved' && (
          <>
            <button type="button" className="btn-secondary" disabled={act.isPending || (mode !== 'none' && !drawn)} onClick={() => run('update', edits)}>Save changes</button>
            <button type="button" className="btn-primary" disabled={act.isPending}
              onClick={() => { setError(null); act.mutate({ path: `/admin/barriers/${id}/resolve/`, body: { comment } }) }}>Mark resolved</button>
          </>
        )}
        <button type="button" className="btn ml-auto text-neutral-700 hover:bg-neutral-100" onClick={onDone}>Close</button>
      </div>
      {act.isSuccess && <p role="status" className="text-success">Saved. The change is recorded in the audit log.</p>}

      <details>
        <summary className="cursor-pointer text-sm font-medium text-brand-700">History</summary>
        <ol className="mt-2 space-y-1 text-sm text-neutral-700">
          {r.history.map((h, i) => <li key={i}>{formatDate(h.at)} — {h.from_status || 'new'} → {h.to_status}{h.comment ? ` (${h.comment})` : ''}</li>)}
        </ol>
      </details>
    </article>
  )
}
