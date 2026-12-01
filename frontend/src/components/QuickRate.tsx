import { useQueryClient } from '@tanstack/react-query'
import { CircleCheck } from 'lucide-react'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { BuildingDetail, TriState } from '../lib/buildings'
import { today } from './DataInputs'

const CHOICES: { value: Exclude<TriState, 'unknown'>; glyph: string; label: string; meaning: string; cls: string }[] = [
  { value: 'yes', glyph: '✓', label: 'Yes', meaning: 'Step-free, or a good ramp or lift', cls: 'border-success text-[#1f5e3e] hover:bg-success-soft' },
  { value: 'limited', glyph: '~', label: 'Partly', meaning: 'One small step, or only with help', cls: 'border-accent-600 text-accent-700 hover:bg-accent-50' },
  { value: 'no', glyph: '✕', label: 'No', meaning: 'Steps and no ramp or lift', cls: 'border-danger text-[#8c2a1f] hover:bg-danger-soft' },
]

/**
 * One-tap rating, in the spirit of Wheelmap's traffic-light rating: the fastest way for a
 * passer-by to fill a gap. Sent as a visitor answer and checked by a moderator first.
 */
export function QuickRate({ building }: { building: BuildingDetail }) {
  const { user, authFetch } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const client = useQueryClient()
  const [state, setState] = useState<{ kind: 'idle' | 'sending' | 'sent' } | { kind: 'error'; message: string }>({ kind: 'idle' })
  const current = building.access.step_free_entrance

  async function rate(value: string) {
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(location.pathname + '#rate')}`)
      return
    }
    setState({ kind: 'sending' })
    const body = new FormData()
    body.set('answers', JSON.stringify({ step_free_entrance: value }))
    body.set('visited_on', today())
    body.set('note', 'Quick rating')
    try {
      await authFetch(`/buildings/${building.id}/contributions/`, { method: 'POST', body })
      setState({ kind: 'sent' })
      client.invalidateQueries({ queryKey: ['my-contributions'] })
    } catch (err) {
      setState({ kind: 'error', message: err instanceof ApiError ? err.message : 'Sending failed. Please try again.' })
    }
  }

  return (
    <section id="rate" aria-labelledby="rate-title" className="mt-5 scroll-mt-20 rounded-[var(--radius-card)] border-2 border-brand-200 p-4">
      <h2 id="rate-title" className="text-xl">
        {current.value === 'unknown' ? 'Do you know this place? Rate it in one tap' : 'Been here recently? Confirm or correct'}
      </h2>
      <p className="mt-1 text-[15px] text-neutral-700">Can a wheelchair user get in without steps?</p>
      {state.kind === 'sent' ? (
        <p role="status" className="mt-3 flex gap-2 rounded-lg bg-success-soft p-3 text-[#1f5e3e]">
          <CircleCheck className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> Thank you. A moderator will check your rating before it appears.
        </p>
      ) : (
        <>
          <div className="mt-3 grid grid-cols-3 gap-2" role="group" aria-label="Rate the way in">
            {CHOICES.map((c) => (
              <button key={c.value} type="button" onClick={() => rate(c.value)} disabled={state.kind === 'sending'}
                className={`flex min-h-20 flex-col items-center justify-center rounded-lg border-2 bg-white px-1 py-2 text-center transition-colors duration-200 ${c.cls}`}>
                <span aria-hidden="true" className="text-2xl font-bold leading-none">{c.glyph}</span>
                <span className="mt-1 font-semibold">{c.label}</span>
                <span className="mt-0.5 text-xs leading-tight text-neutral-700">{c.meaning}</span>
              </button>
            ))}
          </div>
          {!user && <p className="mt-2 text-sm text-neutral-600">You’ll be asked to sign in first, so moderators can follow up.</p>}
          {state.kind === 'error' && <p role="alert" className="mt-2 text-[15px] font-medium text-danger">{state.message}</p>}
        </>
      )}
    </section>
  )
}
