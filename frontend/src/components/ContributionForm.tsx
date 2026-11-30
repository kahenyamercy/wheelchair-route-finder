import { useQueryClient } from '@tanstack/react-query'
import { CircleAlert, CircleCheck, HandHeart } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { BuildingDetail } from '../lib/buildings'
import { VISITOR_BUILDING_QUESTIONS, VISITOR_ENTRANCE_QUESTIONS } from '../lib/contributions'
import { AnswerChoice, PhotoPicker, today, type Answer } from './DataInputs'

/** "Been here? Help others": visitor answers, checked by a moderator before they are shown. */
export function ContributionPanel({ building }: { building: BuildingDetail }) {
  const { user, authFetch } = useAuth()
  const location = useLocation()
  const client = useQueryClient()
  const [open, setOpen] = useState(false)
  const [scope, setScope] = useState<string>('')  // '' = whole building, else entrance id
  const [answers, setAnswers] = useState<Record<string, Answer>>({})
  const [visited, setVisited] = useState(today())
  const [note, setNote] = useState('')
  const [photos, setPhotos] = useState<File[]>([])
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)

  const questions = scope ? VISITOR_ENTRANCE_QUESTIONS : VISITOR_BUILDING_QUESTIONS
  const given = Object.fromEntries(Object.entries(answers).filter(([k, v]) => v && questions.some((q) => q.type === k)))
  const recorded = building.completeness

  async function send() {
    if (!Object.keys(given).length) { setError('Answer at least one question.'); return }
    const body = new FormData()
    body.set('answers', JSON.stringify(given))
    body.set('visited_on', visited)
    body.set('note', note.trim())
    if (scope) body.set('entrance', scope)
    photos.forEach((p) => body.append('photos', p))
    setSending(true)
    setError(null)
    try {
      await authFetch(`/buildings/${building.id}/contributions/`, { method: 'POST', body, timeoutMs: 60_000 })
      setSent(true)
      client.invalidateQueries({ queryKey: ['my-contributions'] })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sending failed. Please try again.')
    } finally {
      setSending(false)
    }
  }

  return (
    <section aria-labelledby="help-title" className="mt-6 rounded-[var(--radius-card)] border border-brand-200 bg-brand-50 p-5">
      <h2 id="help-title" className="flex items-center gap-2 text-2xl">
        <HandHeart className="size-6 text-brand-700" aria-hidden="true" /> Been here? Help others
      </h2>
      <p className="mt-1 text-[15px] text-neutral-800">
        {recorded.total > 0 && recorded.recorded < recorded.total
          ? `${recorded.total - recorded.recorded} details about this place are not recorded yet. `
          : ''}
        Your answers help wheelchair users know what to expect. A moderator checks them first.
      </p>

      {sent ? (
        <p role="status" className="mt-4 flex gap-2 rounded-lg bg-success-soft p-3 text-[#1f5e3e]">
          <CircleCheck className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
          Thank you. Your answers will appear here once a moderator has checked them. You can follow them in My reports.
        </p>
      ) : !user ? (
        <Link to={`/login?next=${encodeURIComponent(location.pathname)}`} className="btn-primary mt-4">Sign in to answer</Link>
      ) : !open ? (
        <button type="button" className="btn-primary mt-4" onClick={() => setOpen(true)}>Answer a few questions</button>
      ) : (
        <div className="mt-4 grid gap-4">
          {building.entrances.length > 0 && (
            <div>
              <label htmlFor="contrib-scope" className="mb-1 block text-sm font-semibold text-neutral-800">About</label>
              <select id="contrib-scope" value={scope} onChange={(e) => { setScope(e.target.value); setAnswers({}) }}
                className="h-12 w-full rounded-lg border border-neutral-300 bg-white px-3">
                <option value="">The whole building</option>
                {building.entrances.map((e) => <option key={e.id} value={e.id}>Entrance: {e.name}</option>)}
              </select>
            </div>
          )}
          <div className="divide-y divide-brand-100 rounded-lg bg-white px-4">
            {questions.map((q) => (
              <AnswerChoice key={q.type} label={q.label} hint={'hint' in q ? q.hint : undefined}
                value={answers[q.type] ?? ''} onChange={(v) => setAnswers({ ...answers, [q.type]: v })} />
            ))}
          </div>
          <div>
            <label htmlFor="contrib-date" className="mb-1 block text-sm font-semibold text-neutral-800">When were you there?</label>
            <input id="contrib-date" type="date" max={today()} value={visited} onChange={(e) => setVisited(e.target.value)}
              className="h-12 rounded-lg border border-neutral-300 bg-white px-3" />
          </div>
          <div>
            <label htmlFor="contrib-note" className="mb-1 block text-sm font-semibold text-neutral-800">Anything else? (optional)</label>
            <textarea id="contrib-note" rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Ramp is at the back, ask security to open the gate." className="w-full rounded-lg border border-neutral-300 bg-white p-3" />
          </div>
          <PhotoPicker photos={photos} onChange={setPhotos} />
          {error && (
            <p role="alert" className="flex gap-2 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">
              <CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> {error}
            </p>
          )}
          <div className="flex flex-wrap gap-3">
            <button type="button" className="btn-primary" onClick={send} disabled={sending}>
              {sending ? 'Sending…' : `Send ${Object.keys(given).length || ''} answer${Object.keys(given).length === 1 ? '' : 's'}`.replace('  ', ' ')}
            </button>
            <button type="button" className="btn-secondary" onClick={() => setOpen(false)} disabled={sending}>Cancel</button>
          </div>
        </div>
      )}
    </section>
  )
}
