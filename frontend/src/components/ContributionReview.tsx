import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, CircleAlert, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { formatDate } from '../lib/buildings'
import { ANSWER_LABEL, type Contribution } from '../lib/contributions'

type Tab = 'pending' | 'accepted' | 'rejected'

/** Moderators check visitors' answers before they change a building's record. */
export function ContributionReview() {
  const { authFetch } = useAuth()
  const [tab, setTab] = useState<Tab>('pending')
  const q = useQuery({
    queryKey: ['contributions', tab],
    queryFn: () => authFetch<{ results: Contribution[]; status_counts: Record<Tab, number> }>(`/admin/contributions/?status=${tab}`),
  })
  return (
    <section aria-labelledby="contrib-title" className="mx-auto w-full max-w-3xl">
      <h2 id="contrib-title" className="text-3xl">Visitor answers about buildings</h2>
      <div role="tablist" aria-label="Answer status" className="mt-4 flex flex-wrap gap-2">
        {(['pending', 'accepted', 'rejected'] as Tab[]).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} type="button" onClick={() => setTab(t)}
            className={`min-h-11 rounded-full border px-4 text-[15px] ${tab === t ? 'border-brand-600 bg-brand-600 text-white' : 'border-neutral-300 bg-white'}`}>
            {{ pending: 'To review', accepted: 'Accepted', rejected: 'Not accepted' }[t]} ({q.data?.status_counts?.[t] ?? '…'})
          </button>
        ))}
      </div>
      {q.isError && <p role="alert" className="mt-4 text-danger">Could not load answers.</p>}
      {q.data?.results.length === 0 && <p className="mt-4 text-neutral-700">Nothing here.</p>}
      <ul className="mt-4 grid grid-cols-1 gap-4">
        {q.data?.results.map((c) => <li key={c.id}><ContributionCard c={c} /></li>)}
      </ul>
    </section>
  )
}

function ContributionCard({ c }: { c: Contribution }) {
  const { authFetch } = useAuth()
  const client = useQueryClient()
  const pending = c.status === 'pending'
  const [chosen, setChosen] = useState<string[]>(c.answers.filter((a) => a.current?.verification_status !== 'verified').map((a) => a.feature_type))
  const [comment, setComment] = useState('')
  const [error, setError] = useState<string | null>(null)
  const review = useMutation({
    mutationFn: (body: Record<string, unknown>) => authFetch<Contribution>(`/admin/contributions/${c.id}/review/`, { method: 'PATCH', body }),
    onSuccess: () => { client.invalidateQueries({ queryKey: ['contributions'] }); client.invalidateQueries({ queryKey: ['building', c.building.id] }) },
    onError: (err) => setError(err instanceof ApiError ? err.message : 'Review failed.'),
  })

  return (
    <article className="card p-5">
      <header>
        <Link to={`/buildings/${c.building.id}`} className="font-serif text-xl text-ink underline-offset-4 hover:underline">{c.building.name}</Link>
        <p className="text-sm text-neutral-600">
          {c.entrance ? `Entrance: ${c.entrance.name} · ` : 'Whole building · '}visited {formatDate(c.visited_on)} · by {c.contributor} · sent {formatDate(c.created_at)}
        </p>
      </header>
      <fieldset className="mt-3">
        <legend className="sr-only">Answers to accept</legend>
        <ul className="divide-y divide-neutral-200">
          {c.answers.map((a) => {
            const verified = a.current?.verification_status === 'verified'
            return (
              <li key={a.feature_type} className="flex items-start gap-3 py-2.5">
                {pending && (
                  <input type="checkbox" className="mt-1 size-5 accent-brand-600" disabled={verified}
                    aria-label={`Accept: ${a.label}`} checked={chosen.includes(a.feature_type)}
                    onChange={(e) => setChosen(e.target.checked ? [...chosen, a.feature_type] : chosen.filter((x) => x !== a.feature_type))} />
                )}
                <span className="flex-1">
                  <span className="block font-medium">{a.label}</span>
                  <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-sm text-neutral-700">
                    Now: {ANSWER_LABEL[a.current?.value_state ?? 'unknown']}
                    <ArrowRight className="size-3.5" aria-hidden="true" />
                    <strong>Visitor says: {ANSWER_LABEL[a.value_state]}</strong>
                    {!pending && a.accepted !== null && <span>· {a.accepted ? 'accepted' : 'not used'}</span>}
                  </span>
                  {verified && (
                    <span className="mt-1 flex items-center gap-1 text-xs text-success">
                      <ShieldCheck className="size-3.5" aria-hidden="true" /> Already checked on site — won’t be changed
                    </span>
                  )}
                </span>
              </li>
            )
          })}
        </ul>
      </fieldset>
      {c.note && <p className="mt-2 rounded-lg bg-neutral-50 p-3 text-[15px]">“{c.note}”</p>}
      {c.photos.length > 0 && (
        <ul className="mt-3 flex gap-2">
          {c.photos.map((p, i) => (
            <li key={p.id}><a href={p.url} target="_blank" rel="noopener noreferrer">
              <img src={p.url} alt={`Visitor photo ${i + 1} of ${c.building.name}`} className="size-24 rounded-lg object-cover" />
            </a></li>
          ))}
        </ul>
      )}
      {c.review_comment && <p className="mt-2 text-sm text-neutral-700">Moderator note: {c.review_comment}</p>}
      {pending && (
        <>
          <label htmlFor={`rc-${c.id}`} className="mt-3 block text-sm font-semibold">Note to the visitor (required to reject)</label>
          <textarea id={`rc-${c.id}`} rows={2} value={comment} onChange={(e) => setComment(e.target.value)} className="mt-1 w-full rounded-lg border border-neutral-300 p-3" />
          {error && <p role="alert" className="mt-2 flex gap-2 text-[#8c2a1f]"><CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />{error}</p>}
          <div className="mt-3 flex flex-wrap gap-3">
            <button type="button" className="btn-primary" disabled={review.isPending || !chosen.length}
              onClick={() => { setError(null); review.mutate({ action: 'accept', comment, accept: chosen }) }}>
              Accept {chosen.length} answer{chosen.length === 1 ? '' : 's'}
            </button>
            <button type="button" className="btn-secondary" disabled={review.isPending}
              onClick={() => { setError(null); review.mutate({ action: 'reject', comment }) }}>Reject</button>
          </div>
        </>
      )}
    </article>
  )
}
