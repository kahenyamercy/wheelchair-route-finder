import { Camera, Trash2 } from 'lucide-react'
import { useEffect, useId, useMemo, useState } from 'react'

export type Answer = 'yes' | 'no' | 'limited' | ''

const OPTIONS: { value: Answer; label: string }[] = [
  { value: 'yes', label: 'Yes' },
  { value: 'no', label: 'No' },
  { value: 'limited', label: 'Partly' },
  { value: '', label: 'Don’t know' },
]

/** Large, labelled Yes / No / Partly / Don't know choice. "Don't know" is never sent. */
export function AnswerChoice({ label, hint, value, onChange, skipLabel = 'Don’t know' }: {
  label: string; hint?: string; value: Answer; onChange: (v: Answer) => void; skipLabel?: string
}) {
  const name = useId()
  return (
    <fieldset className="py-3">
      <legend className="font-medium text-ink">{label}</legend>
      {hint && <p className="text-sm text-neutral-600">{hint}</p>}
      <div className="mt-2 grid grid-cols-4 gap-1.5">
        {OPTIONS.map((o) => (
          <label key={o.value || 'skip'}
            className={`flex min-h-11 cursor-pointer items-center justify-center rounded-lg border px-1 text-center text-[15px] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent-500 ${
              value === o.value
                ? o.value === '' ? 'border-neutral-500 bg-neutral-100 font-semibold' : 'border-brand-600 bg-brand-600 font-semibold text-white'
                : 'border-neutral-300 bg-white'}`}>
            <input type="radio" name={name} value={o.value} checked={value === o.value} onChange={() => onChange(o.value)} className="sr-only" />
            {o.value === '' ? skipLabel : o.label}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

const MAX_PHOTOS = 3
const MAX_MB = 5

export function PhotoPicker({ photos, onChange, hint }: { photos: File[]; onChange: (f: File[]) => void; hint?: string }) {
  const [error, setError] = useState<string | null>(null)
  const previews = useMemo(() => photos.map((f) => URL.createObjectURL(f)), [photos])
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews])

  function add(list: FileList | null) {
    setError(null)
    if (!list) return
    const next = [...photos]
    for (const f of Array.from(list)) {
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(f.type)) { setError('Use JPEG, PNG or WebP photos.'); continue }
      if (f.size > MAX_MB * 1024 * 1024) { setError(`Each photo must be under ${MAX_MB} MB.`); continue }
      if (next.length >= MAX_PHOTOS) { setError(`You can add up to ${MAX_PHOTOS} photos.`); break }
      next.push(f)
    }
    onChange(next)
  }

  return (
    <div>
      <p className="mb-1 text-sm font-semibold text-neutral-800">Photos (optional, up to {MAX_PHOTOS})</p>
      <label className="btn-secondary cursor-pointer has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent-500">
        <Camera className="size-5" aria-hidden="true" /> Add photo
        <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" multiple className="sr-only"
          onChange={(e) => { add(e.target.files); e.target.value = '' }} disabled={photos.length >= MAX_PHOTOS} />
      </label>
      <p className="mt-1 text-sm text-neutral-600">{hint ?? 'Show the entrance, ramp, lift or toilet. Avoid people’s faces. Location data inside photos is removed.'}</p>
      {error && <p role="alert" className="mt-1 text-sm font-medium text-danger">{error}</p>}
      {photos.length > 0 && (
        <ul className="mt-3 grid grid-cols-3 gap-2">
          {photos.map((_, i) => (
            <li key={previews[i]} className="relative">
              <img src={previews[i]} alt={`Photo ${i + 1} to upload`} className="aspect-square w-full rounded-lg object-cover" />
              <button type="button" onClick={() => onChange(photos.filter((_, j) => j !== i))}
                className="absolute right-1 top-1 flex size-10 items-center justify-center rounded-full bg-white/95" aria-label={`Remove photo ${i + 1}`}>
                <Trash2 className="size-5 text-danger" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export const today = () => new Date().toLocaleDateString('en-CA')
