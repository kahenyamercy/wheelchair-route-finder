import { useQuery } from '@tanstack/react-query'
import { CircleCheck, CircleX, Clock, Flag, Wrench } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { STATUS_TEXT, type BarrierStatus, type MyReport } from '../lib/barriers'
import { ANSWER_LABEL, type Contribution } from '../lib/contributions'
import type { Page } from '../lib/buildings'
import { formatDate } from '../lib/buildings'
import { RequireSignIn } from './AccountPage'

const STATUS_STYLE: Record<BarrierStatus, { icon: typeof Clock; cls: string }> = {
  pending: { icon: Clock, cls: 'bg-neutral-100 text-neutral-800' },
  approved: { icon: CircleCheck, cls: 'bg-success-soft text-[#1f5e3e]' },
  rejected: { icon: CircleX, cls: 'bg-danger-soft text-[#8c2a1f]' },
  resolved: { icon: Wrench, cls: 'bg-info-50 text-info-800' },
}

export function StatusBadge({ status, expired }: { status: BarrierStatus; expired?: boolean }) {
  const s = STATUS_STYLE[status]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-sm font-semibold ${s.cls}`}>
      <s.icon className="size-4" aria-hidden="true" />
      {expired ? 'Approved — expired' : STATUS_TEXT[status]}
    </span>
  )
}

export function MyReportsPage() {
  return (
    <RequireSignIn reason="Sign in to see the barriers you have reported.">
      <MyReports />
    </RequireSignIn>
  )
}

function MyReports() {
  const { authFetch } = useAuth()
  const q = useQuery({ queryKey: ['my-reports'], queryFn: () => authFetch<Page<MyReport>>('/my-reports/') })
  const contribs = useQuery({ queryKey: ['my-contributions'], queryFn: () => authFetch<Contribution[]>('/my-contributions/') })

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-6 lg:py-10">
      <p className="eyebrow">Account</p>
      <h1 className="mt-2 text-4xl">My reports</h1>
      <Link to="/report" className="btn-primary mt-5"><Flag className="size-5" aria-hidden="true" /> Report a barrier</Link>

      {q.isPending && <p role="status" className="mt-6 text-neutral-700">Loading…</p>}
      {q.isError && <p role="alert" className="mt-6 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">{q.error instanceof ApiError ? q.error.message : 'Could not load your reports.'}</p>}
      {q.data && q.data.results.length === 0 && <p className="mt-6 text-neutral-700">You have not reported any barriers yet.</p>}

      <ul className="mt-6 grid gap-4">
        {q.data?.results.map((r) => (
          <li key={r.id} className="card p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-mono text-sm text-neutral-600">{r.reference}</p>
                <h2 className="mt-1 text-xl">{r.category_label}</h2>
              </div>
              <StatusBadge status={r.status} expired={r.status === 'approved' && !r.is_active} />
            </div>
            <p className="mt-2 text-neutral-800">{r.description}</p>
            <p className="mt-2 text-sm text-neutral-600">
              Sent {formatDate(r.created_at)} · seen {formatDate(r.observed_on)} · {r.permanence}
              {r.expires_at && ` · until ${formatDate(r.expires_at)}`}
            </p>
            {r.moderator_comment && (
              <p className="mt-3 rounded-lg bg-brand-50 p-3 text-[15px] text-brand-800"><strong>Moderator:</strong> {r.moderator_comment}</p>
            )}
            {r.photos.length > 0 && (
              <ul className="mt-3 flex gap-2">
                {r.photos.map((p, i) => (
                  <li key={p.id}><img src={p.url} alt={`Photo ${i + 1} of report ${r.reference}`} className="size-20 rounded-lg object-cover" loading="lazy" /></li>
                ))}
              </ul>
            )}
            <details className="mt-3">
              <summary className="cursor-pointer text-sm font-medium text-brand-700">History</summary>
              <ol className="mt-2 space-y-1 text-sm text-neutral-700">
                {r.history.map((h, i) => (
                  <li key={i}>{formatDate(h.at)} — {STATUS_TEXT[h.to_status as BarrierStatus] ?? h.to_status}{h.comment ? ` (${h.comment})` : ''}</li>
                ))}
              </ol>
            </details>
          </li>
        ))}
      </ul>

      <section aria-labelledby="my-answers" className="mt-10">
        <h2 id="my-answers" className="text-3xl">My answers about buildings</h2>
        {contribs.data?.length === 0 && <p className="mt-3 text-neutral-700">None yet. Open any building and use “Been here? Help others”.</p>}
        <ul className="mt-4 grid gap-3">
          {contribs.data?.map((c) => (
            <li key={c.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <Link to={`/buildings/${c.building.id}`} className="font-serif text-lg text-ink underline-offset-4 hover:underline">{c.building.name}</Link>
                <span className="rounded-full bg-neutral-100 px-2.5 py-1 text-sm font-semibold">{c.status_label}</span>
              </div>
              <p className="text-sm text-neutral-600">{c.entrance ? `Entrance: ${c.entrance.name} · ` : ''}visited {formatDate(c.visited_on)}</p>
              <ul className="mt-2 text-[15px]">
                {c.answers.map((a) => (
                  <li key={a.feature_type}>
                    {a.label}: <strong>{ANSWER_LABEL[a.value_state]}</strong>
                    {a.accepted === true && ' · added'}{a.accepted === false && ' · not used'}
                  </li>
                ))}
              </ul>
              {c.review_comment && <p className="mt-2 rounded-lg bg-brand-50 p-3 text-[15px] text-brand-800"><strong>Moderator:</strong> {c.review_comment}</p>}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
