import { zodResolver } from '@hookform/resolvers/zod'
import { Camera, CircleAlert, CircleCheck, Crosshair, LoaderCircle, Trash2, WifiOff } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useSearchParams } from 'react-router-dom'
import { z } from 'zod'
import { PickMap } from '../components/map/PickMap'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import { CATEGORIES, newSubmissionId, type Category, type MyReport } from '../lib/barriers'
import { parseLatLng } from '../lib/routing'
import { GeoError, getCurrentPosition } from '../lib/geolocation'
import { RequireSignIn } from './AccountPage'

const MAX_PHOTOS = 3
const MAX_MB = 5
const today = () => new Date().toLocaleDateString('en-CA') // YYYY-MM-DD in local time

export const detailsSchema = z.object({
  description: z.string().trim().min(10, 'Describe the barrier in at least 10 characters.').max(2000, 'Keep it under 2,000 characters.'),
  permanence: z.enum(['temporary', 'permanent'], { message: 'Choose whether it is temporary or permanent.' }),
  observed_on: z.string().min(1, 'Choose the date you saw it.').refine((d) => d <= today(), 'The date cannot be in the future.'),
})
type Details = z.infer<typeof detailsSchema>

const STEPS = ['Where', 'What', 'Details', 'Check and send']

export function ReportPage() {
  return (
    <RequireSignIn reason="Reports come from signed-in users so moderators can follow up and you can track what happens to yours.">
      <ReportForm />
    </RequireSignIn>
  )
}

function ReportForm() {
  const { authFetch } = useAuth()
  const [params] = useSearchParams()
  const [step, setStep] = useState(0)
  const [point, setPoint] = useState(() => parseLatLng(params.get('at')))
  const [category, setCategory] = useState<Category | null>(null)
  const [photos, setPhotos] = useState<File[]>([])
  const [photoError, setPhotoError] = useState<string | null>(null)
  const [geo, setGeo] = useState<{ busy: boolean; error?: string }>({ busy: false })
  const [submissionId, setSubmissionId] = useState(newSubmissionId)
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState<string | null>(null)
  const [done, setDone] = useState<MyReport | null>(null)
  const online = typeof navigator === 'undefined' || navigator.onLine !== false

  const form = useForm<Details>({ resolver: zodResolver(detailsSchema), defaultValues: { description: '', permanence: undefined, observed_on: today() } })
  const previews = useMemo(() => photos.map((f) => URL.createObjectURL(f)), [photos])
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews])
  useEffect(() => {
    document.getElementById('step-title')?.focus()
  }, [step])

  async function useLocation() {
    setGeo({ busy: true })
    try {
      const fix = await getCurrentPosition()
      setPoint({ lat: fix.lat, lng: fix.lng })
      setGeo({ busy: false })
    } catch (err) {
      setGeo({ busy: false, error: err instanceof GeoError ? err.message : 'Could not find your location.' })
    }
  }

  function addPhotos(list: FileList | null) {
    setPhotoError(null)
    if (!list) return
    const next = [...photos]
    for (const f of Array.from(list)) {
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(f.type)) { setPhotoError('Use JPEG, PNG or WebP photos.'); continue }
      if (f.size > MAX_MB * 1024 * 1024) { setPhotoError(`Each photo must be under ${MAX_MB} MB.`); continue }
      if (next.length >= MAX_PHOTOS) { setPhotoError(`You can add up to ${MAX_PHOTOS} photos.`); break }
      next.push(f)
    }
    setPhotos(next)
  }

  async function send() {
    if (!point || !category) return
    const v = form.getValues()
    const body = new FormData()
    body.set('client_submission_id', submissionId)
    body.set('category', category)
    body.set('description', v.description.trim())
    body.set('lat', point.lat.toFixed(6))
    body.set('lng', point.lng.toFixed(6))
    body.set('permanence', v.permanence)
    body.set('observed_on', v.observed_on)
    photos.forEach((p) => body.append('photos', p))
    setSending(true)
    setSendError(null)
    try {
      setDone(await authFetch<MyReport>('/barriers/', { method: 'POST', body, timeoutMs: 60_000 }))
    } catch (err) {
      setSendError(err instanceof ApiError ? err.message : 'Sending failed. Please try again.')
    } finally {
      setSending(false)
    }
  }

  if (done) {
    return (
      <div className="mx-auto w-full max-w-2xl px-4 py-10">
        <CircleCheck className="size-12 text-success" aria-hidden="true" />
        <h1 className="mt-3 text-4xl">Thank you — report sent</h1>
        <p className="mt-3 text-lg text-neutral-800">Your reference is <strong className="font-mono">{done.reference}</strong>.</p>
        {done.duplicate_submission && <p className="mt-2 text-neutral-700">This report had already been received, so it was not sent twice.</p>}
        {done.possible_duplicate && (
          <p className="mt-2 text-neutral-700">Someone reported something similar nearby ({done.possible_duplicate.reference}). A moderator will check both.</p>
        )}
        <h2 className="mt-6 text-2xl">What happens next</h2>
        <ol className="mt-2 list-decimal space-y-1 pl-6 text-neutral-800">
          <li>A moderator checks the report and photos.</li>
          <li>If approved, it appears on the map and new wheelchair routes avoid it.</li>
          <li>When it is fixed, a moderator marks it resolved.</li>
        </ol>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link to="/my-reports" className="btn-primary">See my reports</Link>
          <button type="button" className="btn-secondary" onClick={() => {
            setDone(null); setStep(0); setPoint(null); setCategory(null); setPhotos([]); form.reset({ description: '', observed_on: today() })
            setSubmissionId(newSubmissionId())
          }}>Report another</button>
        </div>
      </div>
    )
  }

  const cat = CATEGORIES.find((c) => c.value === category)
  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-6 lg:py-10">
      <p className="eyebrow">Report a barrier</p>
      <ol className="mt-3 flex gap-2" aria-label="Progress">
        {STEPS.map((s, i) => (
          <li key={s} aria-current={i === step ? 'step' : undefined}
            className={`flex-1 rounded-full py-1 text-center text-xs font-semibold ${i <= step ? 'bg-brand-600 text-white' : 'bg-neutral-100 text-neutral-600'}`}>
            {i + 1}. {s}
          </li>
        ))}
      </ol>

      {step === 0 && (
        <section className="mt-6">
          <h1 id="step-title" tabIndex={-1} className="text-3xl">Where is it?</h1>
          <p className="mt-2 text-neutral-700">Tap the exact spot on the map, or use your location if you are there now.</p>
          <div className="mt-4 h-72 overflow-hidden rounded-[var(--radius-card)] border border-neutral-200 sm:h-96">
            <PickMap point={point} onPoint={(lat, lng) => setPoint({ lat, lng })} label="Map: tap to mark the barrier" />
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button type="button" onClick={useLocation} className="btn-secondary">
              {geo.busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden="true" /> : <Crosshair className="size-5" aria-hidden="true" />}
              Use my location
            </button>
            <span aria-live="polite" className="text-sm text-neutral-700">
              {point ? `Marked at ${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}` : 'No spot marked yet'}
            </span>
          </div>
          {geo.error && <p role="alert" className="mt-2 text-sm text-danger">{geo.error}</p>}
          <p className="mt-2 text-sm text-neutral-600">Only spots inside the dashed areas can be accepted for now.</p>
          <div className="mt-6 flex justify-end">
            <button type="button" className="btn-primary" disabled={!point} onClick={() => setStep(1)}>Next: what is it?</button>
          </div>
        </section>
      )}

      {step === 1 && (
        <section className="mt-6">
          <h1 id="step-title" tabIndex={-1} className="text-3xl">What kind of barrier?</h1>
          <fieldset className="mt-4">
            <legend className="sr-only">Barrier type</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              {CATEGORIES.map((c) => (
                <label key={c.value} className={`card flex min-h-16 cursor-pointer items-start gap-3 p-4 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent-500 ${
                  category === c.value ? 'border-brand-600 bg-brand-50' : 'hover:bg-neutral-50'}`}>
                  <input type="radio" name="category" value={c.value} checked={category === c.value}
                    onChange={() => setCategory(c.value)} className="mt-1 size-5 accent-brand-600" />
                  <span>
                    <span className="block font-semibold">{c.label}</span>
                    <span className="block text-sm text-neutral-600">{c.hint}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-6 flex justify-between">
            <button type="button" className="btn-secondary" onClick={() => setStep(0)}>Back</button>
            <button type="button" className="btn-primary" disabled={!category} onClick={() => setStep(2)}>Next: details</button>
          </div>
        </section>
      )}

      {step === 2 && (
        <form noValidate className="mt-6 grid gap-5" onSubmit={form.handleSubmit(() => setStep(3))}>
          <h1 id="step-title" tabIndex={-1} className="text-3xl">Tell us more</h1>
          <div>
            <label htmlFor="description" className="mb-1 block text-sm font-semibold text-neutral-800">What is the problem?</label>
            <textarea id="description" rows={4} {...form.register('description')}
              aria-invalid={!!form.formState.errors.description} aria-describedby="description-hint description-error"
              placeholder="e.g. The ramp at the side gate has a 10 cm drop at the bottom."
              className={`w-full rounded-lg border bg-white p-3 text-base ${form.formState.errors.description ? 'border-danger' : 'border-neutral-300'}`} />
            <p id="description-hint" className="mt-1 text-sm text-neutral-600">Say where exactly, and how it blocks a wheelchair. Please don’t include names or phone numbers.</p>
            {form.formState.errors.description && <p id="description-error" className="mt-1 text-sm font-medium text-danger">{form.formState.errors.description.message}</p>}
          </div>

          <div>
            <p className="mb-1 text-sm font-semibold text-neutral-800">Photos (optional, up to {MAX_PHOTOS})</p>
            <label className="btn-secondary cursor-pointer has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent-500">
              <Camera className="size-5" aria-hidden="true" /> Add photo
              <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" multiple className="sr-only"
                onChange={(e) => { addPhotos(e.target.files); e.target.value = '' }} disabled={photos.length >= MAX_PHOTOS} />
            </label>
            <p className="mt-1 text-sm text-neutral-600">Avoid people’s faces and number plates. Location data inside photos is removed on upload.</p>
            {photoError && <p role="alert" className="mt-1 text-sm font-medium text-danger">{photoError}</p>}
            {photos.length > 0 && (
              <ul className="mt-3 grid grid-cols-3 gap-2">
                {photos.map((_, i) => (
                  <li key={previews[i]} className="relative">
                    <img src={previews[i]} alt={`Photo ${i + 1} to upload`} className="aspect-square w-full rounded-lg object-cover" />
                    <button type="button" onClick={() => setPhotos(photos.filter((_, j) => j !== i))}
                      className="absolute right-1 top-1 flex size-10 items-center justify-center rounded-full bg-white/95" aria-label={`Remove photo ${i + 1}`}>
                      <Trash2 className="size-5 text-danger" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <fieldset>
            <legend className="mb-1 text-sm font-semibold text-neutral-800">Is it temporary or permanent?</legend>
            <div className="flex flex-wrap gap-3">
              {[['temporary', 'Temporary (e.g. works, parked car)'], ['permanent', 'Permanent (e.g. stairs, missing ramp)']].map(([v, l]) => (
                <label key={v} className="flex min-h-11 items-center gap-2 text-[15px]">
                  <input type="radio" value={v} {...form.register('permanence')} className="size-5 accent-brand-600" /> {l}
                </label>
              ))}
            </div>
            {form.formState.errors.permanence && <p className="mt-1 text-sm font-medium text-danger">{form.formState.errors.permanence.message}</p>}
          </fieldset>

          <div>
            <label htmlFor="observed_on" className="mb-1 block text-sm font-semibold text-neutral-800">When did you see it?</label>
            <input id="observed_on" type="date" max={today()} {...form.register('observed_on')}
              className="h-12 rounded-lg border border-neutral-300 bg-white px-3 text-base" />
            {form.formState.errors.observed_on && <p className="mt-1 text-sm font-medium text-danger">{form.formState.errors.observed_on.message}</p>}
          </div>

          <div className="flex justify-between">
            <button type="button" className="btn-secondary" onClick={() => setStep(1)}>Back</button>
            <button type="submit" className="btn-primary">Next: check</button>
          </div>
        </form>
      )}

      {step === 3 && point && cat && (
        <section className="mt-6">
          <h1 id="step-title" tabIndex={-1} className="text-3xl">Check and send</h1>
          <dl className="card mt-4 divide-y divide-neutral-200 px-5">
            {[
              ['Type', cat.label],
              ['Where', `${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`],
              ['Description', form.getValues('description')],
              ['Temporary or permanent', form.getValues('permanence') === 'temporary' ? 'Temporary' : 'Permanent'],
              ['Seen on', form.getValues('observed_on')],
              ['Photos', photos.length ? `${photos.length} attached` : 'None'],
            ].map(([k, v]) => (
              <div key={k} className="grid gap-1 py-3 sm:grid-cols-[180px_1fr]">
                <dt className="text-sm text-neutral-600">{k}</dt>
                <dd className="whitespace-pre-wrap text-ink">{v}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-sm text-neutral-600">
            Approved reports are shown publicly on the map with their photos, but never your name or email. <Link to="/privacy" className="underline">Privacy notice</Link>
          </p>
          {!online && (
            <p role="status" className="mt-3 flex gap-2 rounded-lg bg-accent-50 p-3 text-accent-700">
              <WifiOff className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> You are offline. Sending needs a connection; keep this page open and try again when you are back online.
            </p>
          )}
          {sendError && (
            <p role="alert" className="mt-3 flex gap-2 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">
              <CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> {sendError}
            </p>
          )}
          <div className="mt-6 flex justify-between">
            <button type="button" className="btn-secondary" onClick={() => setStep(2)} disabled={sending}>Back</button>
            <button type="button" className="btn-primary" onClick={send} disabled={sending}>
              {sending ? 'Sending…' : 'Send report'}
            </button>
          </div>
        </section>
      )}
    </div>
  )
}
