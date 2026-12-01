import { ClipboardCheck, HandHeart, MapPin, MessageCircleQuestion, Navigation } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '../lib/api'
import { isModerator, useAuth } from '../lib/auth'
import { useCoverageProgress, useMostWanted } from '../lib/buildings'

/** The survey to-do list: important places whose way in nobody has recorded yet. */
export function MostWantedPage() {
  const [area, setArea] = useState('')
  const progress = useCoverageProgress()
  const wanted = useMostWanted(area || undefined)
  const { user } = useAuth()

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-6 lg:py-10">
      <p className="eyebrow">Help fill the map</p>
      <h1 className="mt-2 text-[32px] lg:text-[42px]">Places nobody has checked yet</h1>
      <p className="mt-3 text-lg leading-relaxed text-neutral-800">
        These are places people often need to reach, like clinics, government offices, toilets and banks, where we don’t
        know yet whether a wheelchair user can get in. If you know one, answer a few quick questions. If you can visit,
        even better.
      </p>
      <p className="mt-3 flex gap-2 rounded-lg bg-info-50 p-3 text-[15px] text-info-800">
        <HandHeart className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
        Only answer what you have seen yourself. A moderator checks every answer before it appears.
      </p>

      <fieldset className="mt-6">
        <legend className="mb-2 text-sm font-semibold text-neutral-800">Area</legend>
        <div className="flex flex-wrap gap-2">
          {[{ slug: '', name: 'All areas' }, ...(progress.data ?? [])].map((a) => (
            <label key={a.slug} className={`flex min-h-11 cursor-pointer items-center rounded-full border px-4 text-[15px] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent-500 ${
              area === a.slug ? 'border-brand-600 bg-brand-50 font-semibold text-brand-800' : 'border-neutral-300 bg-white'}`}>
              <input type="radio" name="area" value={a.slug} checked={area === a.slug} onChange={() => setArea(a.slug)} className="sr-only" />
              {a.name}
            </label>
          ))}
        </div>
      </fieldset>

      {wanted.isPending && <p role="status" className="mt-6 text-neutral-700">Loading places…</p>}
      {wanted.isError && (
        <p role="alert" className="mt-6 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">
          The list could not be loaded. {wanted.error instanceof ApiError ? wanted.error.message : ''}
        </p>
      )}
      {wanted.data && (
        <>
          <p className="mt-6 text-[15px] text-neutral-700" aria-live="polite">
            {wanted.data.count === 0
              ? 'Every important place here has an answer. Thank you.'
              : `${wanted.data.count} important place${wanted.data.count === 1 ? '' : 's'} still unknown${wanted.data.count > wanted.data.results.length ? `, showing the first ${wanted.data.results.length}` : ''}`}
          </p>
          <ol className="mt-3 grid gap-3">
            {wanted.data.results.map((p) => (
              <li key={p.id} className="card p-4 sm:p-5">
                <p className="eyebrow">{p.category_label}</p>
                <h2 className="mt-1 text-xl"><Link to={`/buildings/${p.id}`} className="hover:underline">{p.name}</Link></h2>
                <p className="mt-1 flex items-center gap-1.5 text-sm text-neutral-700">
                  <MapPin className="size-4" aria-hidden="true" /> {p.area ?? 'Mapped area'} · {p.reason}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Link to={`/buildings/${p.id}#rate`} className="btn-primary">
                    <MessageCircleQuestion className="size-5" aria-hidden="true" /> I know this place
                  </Link>
                  <Link to={`/route?to=${p.location.lat},${p.location.lng}&toLabel=${encodeURIComponent(p.name)}`} className="btn-secondary">
                    <Navigation className="size-5" aria-hidden="true" /> Go there
                  </Link>
                  {isModerator(user) && (
                    <Link to={`/survey/${p.id}`} className="btn-secondary">
                      <ClipboardCheck className="size-5" aria-hidden="true" /> Survey on site
                    </Link>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  )
}
