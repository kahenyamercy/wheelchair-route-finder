import { useQueryClient } from '@tanstack/react-query'
import { CircleCheck, SkipForward } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { BuildingDetail } from '../lib/buildings'
import { VISITOR_BUILDING_QUESTIONS } from '../lib/contributions'
import { today } from './DataInputs'

type Answer = 'yes' | 'limited' | 'no'

const CHOICES: { value: Answer; glyph: string; label: string; cls: string }[] = [
  { value: 'yes', glyph: '✓', label: 'Yes', cls: 'border-success text-[#1f5e3e] hover:bg-success-soft' },
  { value: 'limited', glyph: '~', label: 'Partly', cls: 'border-accent-600 text-accent-700 hover:bg-accent-50' },
  { value: 'no', glyph: '✕', label: 'No', cls: 'border-danger text-[#8c2a1f] hover:bg-danger-soft' },
]

/** Questions nobody has answered yet for this building, most important first. */
export function openQuestions(b: BuildingDetail) {
  const state = (type: string) =>
    b.features.find((f) => f.feature_type === type)?.value_state
    ?? (type === 'step_free_entrance' ? b.access.step_free_entrance.value : 'unknown')
  return VISITOR_BUILDING_QUESTIONS.filter((q) => state(q.type) === 'unknown')
}

/**
 * Wheelmap-style quick answers, asked one at a time so a page full of gaps becomes a
 * short conversation instead of a wall of "Not recorded yet". Answers go to moderators.
 */
export function QuickRate({ building }: { building: BuildingDetail }) {
  const { user, authFetch } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const client = useQueryClient()
  const [questions] = useState(() => openQuestions(building))
  const confirmMode = questions.length === 0
  const asked = confirmMode ? VISITOR_BUILDING_QUESTIONS.slice(0, 1) : questions
  const [index, setIndex] = useState(0)
  const [answers, setAnswers] = useState<Record<string, Answer>>({})
  const [state, setState] = useState<{ kind: 'asking' | 'sending' | 'sent' } | { kind: 'error'; message: string }>({ kind: 'asking' })
  const count = Object.keys(answers).length
  const done = index >= asked.length
  const q = asked[Math.min(index, asked.length - 1)]
  const questionRef = useRef<HTMLParagraphElement>(null)
  const moved = useRef(false)
  // After each answer, move focus to the new question so the last button doesn't look pre-selected
  // and screen-reader users hear the next question.
  useEffect(() => {
    if (moved.current && !done) questionRef.current?.focus()
  }, [index, done])

  async function send(all: Record<string, Answer>) {
    if (Object.keys(all).length === 0) return
    setState({ kind: 'sending' })
    const body = new FormData()
    body.set('answers', JSON.stringify(all))
    body.set('visited_on', today())
    body.set('note', 'Quick answers')
    try {
      await authFetch(`/buildings/${building.id}/contributions/`, { method: 'POST', body })
      setState({ kind: 'sent' })
      client.invalidateQueries({ queryKey: ['my-contributions'] })
    } catch (err) {
      setState({ kind: 'error', message: err instanceof ApiError ? err.message : 'Sending failed. Try again.' })
    }
  }

  function answer(value: Answer) {
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(location.pathname + '#rate')}`)
      return
    }
    moved.current = true
    const next = { ...answers, [q.type]: value }
    setAnswers(next)
    setIndex(index + 1)
    if (index + 1 >= asked.length) send(next)
  }

  function skip() {
    moved.current = true
    setIndex(index + 1)
    if (index + 1 >= asked.length) send(answers)
  }

  const heading = confirmMode
    ? 'Been here recently? Confirm or correct'
    : `${questions.length} thing${questions.length === 1 ? '' : 's'} nobody has checked yet`

  return (
    <section id="rate" aria-labelledby="rate-title" className="mt-5 scroll-mt-20 rounded-[var(--radius-card)] border-2 border-brand-200 bg-white p-4 sm:p-5">
      <h2 id="rate-title" className="text-xl">{heading}</h2>
      {state.kind === 'sent' ? (
        <p role="status" className="mt-3 flex gap-2 rounded-lg bg-success-soft p-3 text-[#1f5e3e]">
          <CircleCheck className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
          Thank you. {count === 1 ? 'Your answer' : `Your ${count} answers`} will appear once a moderator has checked {count === 1 ? 'it' : 'them'}.
        </p>
      ) : done && count === 0 ? (
        <p className="mt-3 text-neutral-700">No problem. You skipped every question. Come back after your next visit.</p>
      ) : (
        <>
          {!confirmMode && (
            <p className="mt-1 text-sm text-neutral-600">
              You can answer from memory. It takes a few seconds each. Question {Math.min(index + 1, asked.length)} of {asked.length}.
            </p>
          )}
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-neutral-200" aria-hidden="true">
            <div className="h-full rounded-full bg-brand-600 transition-[width] duration-300" style={{ width: `${(100 * index) / asked.length}%` }} />
          </div>
          <p ref={questionRef} tabIndex={-1} className="mt-4 text-lg font-semibold text-ink outline-none" aria-live="polite">{q.label}</p>
          {'hint' in q && q.hint && <p className="mt-0.5 text-sm text-neutral-600">{q.hint}</p>}
          <div className="mt-3 grid grid-cols-3 gap-2" role="group" aria-label="Your answer">
            {CHOICES.map((c) => (
              <button key={c.value} type="button" onClick={() => answer(c.value)} disabled={state.kind === 'sending' || done}
                className={`flex min-h-16 flex-col items-center justify-center rounded-lg border-2 bg-white px-1 py-2 transition-colors duration-200 ${c.cls}`}>
                <span aria-hidden="true" className="text-2xl font-bold leading-none">{c.glyph}</span>
                <span className="mt-1 font-semibold">{c.label}</span>
              </button>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            {asked.length > 1 && !done && (
              <button type="button" onClick={skip} className="inline-flex min-h-11 items-center gap-1.5 font-medium text-brand-700 underline">
                <SkipForward className="size-4" aria-hidden="true" /> Not sure, skip
              </button>
            )}
            {count > 0 && !done && (
              <button type="button" onClick={() => send(answers)} disabled={state.kind === 'sending'} className="btn-secondary">
                Send {count} answer{count === 1 ? '' : 's'} now
              </button>
            )}
          </div>
          {!user && <p className="mt-2 text-sm text-neutral-600">You’ll be asked to sign in first, so moderators can follow up.</p>}
          {state.kind === 'sending' && <p role="status" className="mt-2 text-sm text-neutral-700">Sending…</p>}
          {state.kind === 'error' && (
            <p role="alert" className="mt-2 text-[15px] font-medium text-danger">
              {state.message}{' '}
              <button type="button" onClick={() => send(answers)} className="underline">Try again</button>
            </p>
          )}
        </>
      )}
    </section>
  )
}
