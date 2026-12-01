import { ArrowLeft, BadgeCheck, CircleDashed, ClipboardCheck, DoorOpen, ExternalLink, Flag, Globe, Info, MapPin, Navigation, Phone } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ValueBadge, VerificationBadge } from '../components/AccessBadges'
import { ContributionPanel } from '../components/ContributionForm'
import { QuickRate } from '../components/QuickRate'
import { isModerator, useAuth } from '../lib/auth'
import { BuildingMiniMap } from '../components/map/BuildingMiniMap'
import { ApiError } from '../lib/api'
import { formatDate, useBuilding, type Feature } from '../lib/buildings'

function FeatureRow({ f }: { f: Feature }) {
  const updated = formatDate(f.last_verified_at) ?? formatDate(f.updated_at)
  const showValueLabel = f.numeric_value != null && f.unit
  return (
    <li className="flex flex-col gap-2 py-4 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0">
        <p className="font-medium text-ink">{f.label}</p>
        {f.text_value && <p className="mt-0.5 text-sm text-neutral-700">{f.text_value}</p>}
        <p className="mt-1 text-xs text-neutral-600">
          {f.value_state === 'unknown' ? 'No information yet' : `Source: ${f.source_label}`}
          {f.value_state !== 'unknown' && updated && ` · ${f.verification_status === 'verified' ? 'Checked' : 'Updated'} ${updated}`}
          {f.reverify_by && ` · Re-check by ${formatDate(f.reverify_by)}`}
        </p>
      </div>
      <div className="flex shrink-0 flex-wrap items-center gap-3 sm:flex-col sm:items-end sm:gap-1.5">
        <ValueBadge value={f.value_state} label={showValueLabel ? f.value_label : undefined} />
        {f.value_state !== 'unknown' && <VerificationBadge status={f.verification_status} />}
      </div>
    </li>
  )
}

/** Known details as full rows; the gaps folded into one honest line instead of a wall of "Not recorded yet". */
function FeatureList({ features, emptyText }: { features: Feature[]; emptyText: string }) {
  const known = features.filter((f) => f.value_state !== 'unknown')
  const unknown = features.filter((f) => f.value_state === 'unknown')
  if (features.length === 0) return <p className="py-4 text-neutral-700">{emptyText}</p>
  return (
    <>
      {known.length > 0 ? (
        <ul className="divide-y divide-neutral-200">{known.map((f) => <FeatureRow key={f.id} f={f} />)}</ul>
      ) : (
        <p className="py-4 text-neutral-700">Nobody has recorded anything here yet. You could be the first.</p>
      )}
      {unknown.length > 0 && (
        <details className="group border-t border-neutral-200 py-3">
          <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 text-[15px]">
            <span>
              <span className="font-medium text-ink">Not recorded yet ({unknown.length}): </span>
              <span className="text-neutral-700">{unknown.map((f) => f.label).join(', ')}</span>
            </span>
            <span className="shrink-0 text-sm font-medium text-brand-700 underline group-open:hidden">Show</span>
            <span className="hidden shrink-0 text-sm font-medium text-brand-700 underline group-open:inline">Hide</span>
          </summary>
          <p className="mt-1 text-sm text-neutral-600">“Not recorded yet” means nobody has added this. It does not mean “no”.</p>
          <ul className="divide-y divide-neutral-200">{unknown.map((f) => <FeatureRow key={f.id} f={f} />)}</ul>
        </details>
      )}
    </>
  )
}

export function BuildingPage() {
  const { id } = useParams()
  const { data: b, isPending, isError, error, refetch } = useBuilding(id)
  const { user } = useAuth()
  const { hash } = useLocation()
  useEffect(() => {
    if (b && hash === '#rate') document.getElementById('rate')?.scrollIntoView({ block: 'start' })
  }, [b, hash])
  const [entranceId, setEntranceId] = useState<string | null>(null)

  if (isPending) {
    return <p className="mx-auto w-full max-w-3xl px-4 py-10 text-neutral-700" role="status">Loading building…</p>
  }
  if (isError || !b) {
    const notFound = error instanceof ApiError && error.status === 404
    return (
      <div className="mx-auto w-full max-w-3xl px-4 py-10">
        <h1 className="text-3xl">{notFound ? 'Building not found' : 'Could not load this building'}</h1>
        <p className="mt-3 text-neutral-700">
          {notFound ? 'It may have been removed or archived.' : error instanceof ApiError ? error.message : ''}
        </p>
        <div className="mt-6 flex gap-3">
          {!notFound && <button type="button" onClick={() => refetch()} className="btn-primary">Try again</button>}
          <Link to="/search" className="btn-secondary">Back to search</Link>
        </div>
      </div>
    )
  }

  const selected = b.entrances.find((e) => e.id === entranceId) ?? b.entrances.find((e) => e.is_main) ?? b.entrances[0]
  const isDemo = b.source === 'demo'

  return (
    <article className="mx-auto w-full max-w-3xl px-4 py-6 lg:py-10" aria-labelledby="building-title">
      <Link to="/search" className="inline-flex min-h-11 items-center gap-2 text-[15px] font-medium text-brand-700 hover:text-accent-600">
        <ArrowLeft className="size-4" aria-hidden="true" /> Search
      </Link>

      <p className="eyebrow mt-4">{b.category_label}</p>
      <h1 id="building-title" className="mt-2 text-[32px] lg:text-[42px]">{b.name}</h1>
      <p className="mt-2 flex items-start gap-1.5 text-neutral-700">
        <MapPin className="mt-1 size-4 shrink-0" aria-hidden="true" />
        {[b.address, b.coverage_area?.name].filter(Boolean).join(' · ') || 'Address not recorded'}
      </p>

      <p className={`mt-5 flex gap-2 rounded-lg p-4 text-[15px] ${isDemo ? 'bg-accent-50 text-accent-700' : 'bg-info-50 text-info-800'}`}>
        <Info className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
        {b.data_notice}
      </p>

      <Link
        to={`/route?to=${(selected?.location ?? b.location).lat},${(selected?.location ?? b.location).lng}&toLabel=${encodeURIComponent(
          selected && b.entrances.length > 1 ? `${b.name} — ${selected.name}` : b.name)}`}
        className="btn-primary mt-5 w-full sm:w-auto"
      >
        <Navigation className="size-5" aria-hidden="true" />
        Navigate here{selected && b.entrances.length > 1 ? ` (${selected.name})` : ''}
      </Link>
      <Link to={`/report?at=${(selected?.location ?? b.location).lat},${(selected?.location ?? b.location).lng}`}
        className="btn-secondary mt-3 w-full sm:ml-3 sm:w-auto">
        <Flag className="size-5" aria-hidden="true" /> Report a barrier here
      </Link>
      {isModerator(user) && (
        <Link to={`/survey/${b.id}`} className="btn-secondary mt-3 w-full sm:ml-3 sm:w-auto">
          <ClipboardCheck className="size-5" aria-hidden="true" /> Survey on site
        </Link>
      )}

      {b.completeness.total > 0 && (
        <div className="mt-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2 text-[15px]">
            <span className="font-semibold">{b.completeness.recorded} of {b.completeness.total} details recorded</span>
            <span className="inline-flex items-center gap-1 text-neutral-700">
              {b.completeness.checked
                ? <BadgeCheck className="size-4 text-success" aria-hidden="true" />
                : <CircleDashed className="size-4 text-neutral-500" aria-hidden="true" />}
              {b.completeness.checked ? `${b.completeness.checked} checked on site${b.completeness.last_checked_at ? `, ${formatDate(b.completeness.last_checked_at)}` : ''}` : 'Not checked on site yet'}
            </span>
          </div>
          <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-neutral-200" role="img"
            aria-label={`${b.completeness.recorded} of ${b.completeness.total} details recorded`}>
            <div className="h-full rounded-full bg-brand-600" style={{ width: `${(100 * b.completeness.recorded) / b.completeness.total}%` }} />
          </div>
        </div>
      )}

      {b.description && <p className="mt-5 text-lg leading-relaxed text-neutral-800">{b.description}</p>}

      {(b.website || b.phone) && (
        <ul className="mt-5 flex flex-wrap gap-3">
          {b.website && (
            <li>
              <a href={b.website} target="_blank" rel="noopener noreferrer" className="btn-secondary">
                <Globe className="size-5" aria-hidden="true" /> Website <span className="sr-only">(opens in a new tab)</span>
              </a>
            </li>
          )}
          {b.phone && (
            <li>
              <a href={`tel:${b.phone.replace(/\s+/g, '')}`} className="btn-secondary">
                <Phone className="size-5" aria-hidden="true" /> {b.phone}
              </a>
            </li>
          )}
        </ul>
      )}

      <section aria-labelledby="whole-title" className="mt-6">
        <h2 id="whole-title" className="text-2xl">What we know</h2>
        <div className="card mt-3 px-5">
          <FeatureList features={b.features} emptyText="Nobody has recorded anything here yet. You could be the first." />
        </div>
      </section>

      {!isDemo && <QuickRate building={b} />}

      {b.photos.length > 0 && (
        <section aria-labelledby="photos-title" className="mt-6">
          <h2 id="photos-title" className="sr-only">Photos</h2>
          <ul className="flex snap-x gap-2 overflow-x-auto pb-1">
            {b.photos.map((p, i) => (
              <li key={p.id} className="shrink-0 snap-start">
                <a href={p.url} target="_blank" rel="noopener noreferrer">
                  <img src={p.url} loading="lazy" alt={`Photo ${i + 1} of ${b.name}${p.entrance ? `, ${b.entrances.find((e) => e.id === p.entrance)?.name ?? 'an entrance'}` : ''}, added ${formatDate(p.taken)}`}
                    className="h-40 w-56 rounded-lg object-cover" />
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="mt-6 h-56 overflow-hidden rounded-[var(--radius-card)] border border-neutral-200">
        <BuildingMiniMap building={b} selectedEntranceId={selected?.id} />
      </div>

      {!isDemo && <ContributionPanel building={b} />}

      <section aria-labelledby="entrances-title" className="mt-8">
        <h2 id="entrances-title" className="text-2xl">Entrances</h2>
        {b.entrances.length === 0 ? (
          <p className="mt-2 text-neutral-700">No entrances recorded yet.</p>
        ) : (
          <>
            {b.entrances.length > 1 && (
              <fieldset className="mt-3">
                <legend className="mb-2 text-sm font-semibold text-neutral-800">Choose an entrance</legend>
                <div className="flex flex-wrap gap-2">
                  {b.entrances.map((e) => (
                    <label
                      key={e.id}
                      className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-full border px-4 text-[15px] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent-500 ${
                        e.id === selected?.id ? 'border-brand-600 bg-brand-50 font-semibold text-brand-800' : 'border-neutral-300 bg-white'
                      }`}
                    >
                      <input
                        type="radio"
                        name="entrance"
                        value={e.id}
                        checked={e.id === selected?.id}
                        onChange={() => setEntranceId(e.id)}
                        className="sr-only"
                      />
                      <DoorOpen className="size-4" aria-hidden="true" />
                      {e.name}
                      {e.is_main && <span className="text-xs font-semibold uppercase tracking-wide text-neutral-600">(main)</span>}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            {selected && (
              <div className="card mt-4 px-5">
                <h3 className="pt-4 text-lg">{selected.name}</h3>
                <FeatureList features={selected.features} emptyText="No details recorded for this entrance yet." />
              </div>
            )}
          </>
        )}
      </section>

      <footer className="mt-10 border-t border-neutral-200 pt-4 text-sm text-neutral-600">
        {b.osm ? (
          <p>
            Base data from{' '}
            <a href={b.osm.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-brand-700 underline">
              OpenStreetMap <ExternalLink className="size-3.5" aria-hidden="true" /><span className="sr-only">(opens in a new tab)</span>
            </a>
            . {b.osm.attribution}
          </p>
        ) : isDemo ? (
          <p>Demonstration data created for testing. Not from a real survey or map.</p>
        ) : (
          <p>Added by this app’s administrators.</p>
        )}
        <p className="mt-1">Last updated {formatDate(b.updated_at)}.</p>
      </footer>
    </article>
  )
}
