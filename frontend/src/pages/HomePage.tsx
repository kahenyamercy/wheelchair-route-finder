import { Crosshair, HandHeart, List, LoaderCircle, MapPinned, Search, TriangleAlert, ZoomIn } from 'lucide-react'
import { useCallback, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiStatus } from '../components/ApiStatus'
import { MARKER_STYLE, type MarkerStatus } from '../components/map/BuildingMarkers'
import { NairobiMap, boundsOf, type MapFocus } from '../components/map/NairobiMap'
import { useCategories, useCoverageProgress, type AreaProgress, type TriState } from '../lib/buildings'
import { ApiError } from '../lib/api'
import { GeoError, getCurrentPosition, type GeoFix } from '../lib/geolocation'
import { checkCoverage, useCoverageAreas } from '../lib/queries'

type LocateState =
  | { kind: 'idle' }
  | { kind: 'locating' }
  | { kind: 'done'; tone: 'ok' | 'warn'; message: string }
  | { kind: 'error'; message: string }

function formatDistance(m: number) {
  return m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`
}

function AreaProgressLine({ slug, data, fallback }: { slug: string; data?: AreaProgress[]; fallback: string }) {
  const p = data?.find((a) => a.slug === slug)
  if (!p || p.places === 0) return <span className="block text-sm text-neutral-600">{fallback}</span>
  const pct = Math.round((100 * p.known) / p.places)
  return (
    <>
      <span className="block text-sm text-neutral-700">
        {p.known} of {p.places} places have known access{p.checked ? ` · ${p.checked} checked on site` : ''}
      </span>
      <span className="mt-1.5 block h-1.5 overflow-hidden rounded-full bg-neutral-200" aria-hidden="true">
        <span className="block h-full rounded-full bg-success" style={{ width: `${Math.max(pct, p.known ? 2 : 0)}%` }} />
      </span>
    </>
  )
}

export function HomePage() {
  const areas = useCoverageAreas()
  const progress = useCoverageProgress()
  const [focus, setFocus] = useState<MapFocus>()
  const [userFix, setUserFix] = useState<GeoFix | null>(null)
  const [locate, setLocate] = useState<LocateState>({ kind: 'idle' })
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [knownOnly, setKnownOnly] = useState(false)
  const [markerStatus, setMarkerStatus] = useState<MarkerStatus | null>(null)
  const onMarkerStatus = useCallback((s: MarkerStatus) => setMarkerStatus(s), [])
  const navigate = useNavigate()
  const categories = useCategories()
  const topCategories = (categories.data ?? []).filter((c) => c.count > 0).sort((a, b) => b.count - a.count).slice(0, 6)

  function handleSearch(e: FormEvent) {
    e.preventDefault()
    const q = query.trim()
    navigate(q ? `/search?q=${encodeURIComponent(q)}` : '/search')
  }

  async function handleLocate() {
    setLocate({ kind: 'locating' })
    try {
      const fix = await getCurrentPosition()
      setUserFix(fix)
      setFocus({ key: Date.now(), point: [fix.lat, fix.lng] })
      const result = await checkCoverage(fix.lat, fix.lng)
      if (result.inside && result.area) {
        setLocate({ kind: 'done', tone: 'ok', message: `You are inside ${result.area.name}, which this app covers.` })
      } else if (result.nearest_area && result.distance_m != null) {
        setLocate({
          kind: 'done',
          tone: 'warn',
          message: `You are outside the mapped area — about ${formatDistance(result.distance_m)} from ${result.nearest_area.name}. Information here may be missing.`,
        })
      } else {
        setLocate({ kind: 'done', tone: 'warn', message: 'You are outside the mapped area.' })
      }
    } catch (err) {
      const message = err instanceof GeoError || err instanceof ApiError ? err.message : 'Could not find your location.'
      setLocate({ kind: 'error', message })
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col lg:grid lg:h-[calc(100dvh-4rem)] lg:flex-none lg:grid-cols-[420px_1fr] lg:grid-rows-[minmax(0,1fr)]">
      {/* ------------------------------------------------------------ Panel */}
      <section aria-labelledby="home-title" className="order-2 flex flex-col gap-6 px-4 pb-6 pt-6 lg:order-1 lg:min-h-0 lg:overflow-y-auto lg:border-r lg:border-neutral-200 lg:px-8 lg:pt-10">
        <div>
          <p className="eyebrow">{areas.data?.length ? areas.data.map((a) => a.name).join(' · ') : 'Nairobi metro'}</p>
          <h1 id="home-title" className="mt-3 text-[34px] lg:text-[44px]">Know the way before you go.</h1>
          <p className="mt-3 text-lg leading-relaxed text-neutral-700">
            Check how accessible a building is, then plan a wheelchair route around known barriers.
          </p>
        </div>

        <form role="search" onSubmit={handleSearch}>
          <label htmlFor="building-search" className="mb-2 block text-sm font-semibold text-neutral-800">
            Search buildings
          </label>
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-neutral-500" aria-hidden="true" />
              <input
                id="building-search"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="e.g. hospital, bank, Moi Avenue"
                className="h-14 w-full rounded-lg border border-neutral-300 bg-white pl-12 pr-4 text-base placeholder:text-neutral-500 focus:border-brand-500"
              />
            </div>
            <button type="submit" className="btn-primary">Search</button>
          </div>
        </form>

        {topCategories.length > 0 && (
          <div>
            <p id="cat-label" className="mb-2 text-sm font-semibold text-neutral-800">Show on map</p>
            <div role="group" aria-labelledby="cat-label" className="flex flex-wrap gap-2">
              {[{ value: '', label: 'All places' }, ...topCategories].map((c) => (
                <button
                  key={c.value || 'all'}
                  type="button"
                  aria-pressed={category === c.value}
                  onClick={() => setCategory(c.value)}
                  className={`min-h-11 rounded-full border px-4 text-[15px] transition-colors duration-200 ${
                    category === c.value ? 'border-brand-600 bg-brand-600 text-white' : 'border-neutral-300 bg-white text-neutral-800 hover:bg-neutral-100'
                  }`}
                >
                  {c.label}
                </button>
              ))}
            </div>
            <Link to={category ? `/search?category=${category}` : '/search'} className="mt-3 inline-flex min-h-11 items-center gap-2 font-medium text-brand-700 underline">
              <List className="size-4" aria-hidden="true" /> See these as a list
            </Link>
          </div>
        )}

        <label className="-mt-2 flex min-h-11 items-center gap-3 text-[15px]">
          <input type="checkbox" checked={knownOnly} onChange={(e) => setKnownOnly(e.target.checked)} className="size-5 accent-brand-600" />
          Only show places with known access
        </label>

        <div>
          <button type="button" onClick={handleLocate} disabled={locate.kind === 'locating'} className="btn-secondary w-full">
            {locate.kind === 'locating' ? (
              <LoaderCircle className="size-5 animate-spin" aria-hidden="true" />
            ) : (
              <Crosshair className="size-5" aria-hidden="true" />
            )}
            {locate.kind === 'locating' ? 'Finding your location…' : 'Use my location'}
          </button>
          <div aria-live="polite" className="mt-3">
            {locate.kind === 'done' && (
              <p className={`flex gap-2 rounded-lg p-3 text-[15px] ${locate.tone === 'ok' ? 'bg-success-soft text-[#1f5e3e]' : 'bg-accent-50 text-accent-700'}`}>
                {locate.tone === 'ok' ? <MapPinned className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> : <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />}
                {locate.message}
              </p>
            )}
            {locate.kind === 'error' && (
              <p className="flex gap-2 rounded-lg bg-danger-soft p-3 text-[15px] text-[#8c2a1f]">
                <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
                {locate.message}
              </p>
            )}
          </div>
        </div>

        <section aria-labelledby="coverage-title">
          <h2 id="coverage-title" className="text-2xl">Where we map</h2>
          <p className="mt-1 text-[15px] text-neutral-600">Routes and records are maintained for these areas.</p>

          {areas.isPending && <p className="mt-4 text-neutral-600">Loading areas…</p>}
          {areas.isError && (
            <p role="alert" className="mt-4 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">
              Mapped areas could not be loaded. {areas.error instanceof ApiError ? areas.error.message : ''}
            </p>
          )}
          {areas.data && (
            <ul className="mt-4 grid gap-3">
              {areas.data.map((area) => (
                <li key={area.id}>
                  <button
                    type="button"
                    onClick={() => setFocus({ key: Date.now(), bounds: boundsOf(area) })}
                    className="card group flex min-h-16 w-full items-center gap-4 p-4 text-left transition-colors duration-200 hover:border-brand-300 hover:bg-brand-50"
                  >
                    <span className="flex size-11 shrink-0 items-center justify-center rounded-full bg-brand-100 text-brand-700">
                      <MapPinned className="size-5" aria-hidden="true" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block font-serif text-lg">{area.name}</span>
                      <AreaProgressLine slug={area.slug} data={progress.data} fallback={`${area.city} · show on map`} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <Link to="/most-wanted" className="card mt-3 flex min-h-16 items-center gap-4 border-accent-200 bg-accent-50 p-4 transition-colors duration-200 hover:border-accent-400">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-full bg-white text-accent-700">
              <HandHeart className="size-5" aria-hidden="true" />
            </span>
            <span>
              <span className="block font-semibold text-ink">Help fill the map</span>
              <span className="block text-sm text-neutral-700">See the important places nobody has checked yet</span>
            </span>
          </Link>
          <p className="mt-3 text-xs text-neutral-500">
            Area outlines are approximate study boundaries, not official administrative borders.
          </p>
        </section>

        <footer className="mt-auto flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-4 text-sm text-neutral-600">
          <ApiStatus />
          <span>Map data © OpenStreetMap contributors</span>
        </footer>
      </section>

      {/* ------------------------------------------------------------ Map */}
      <section aria-label="Map" className="relative order-1 h-[48dvh] min-h-[320px] border-b border-neutral-200 lg:order-2 lg:h-auto lg:border-b-0">
        <div className="absolute inset-0">
          <NairobiMap areas={areas.data ?? []} focus={focus} userFix={userFix} category={category || undefined}
            knownOnly={knownOnly} onMarkerStatus={onMarkerStatus} />
        </div>
        <div className="pointer-events-none absolute inset-x-3 bottom-7 z-[500] flex flex-col items-start gap-2 sm:inset-x-auto sm:right-3 sm:items-end">
          <div aria-live="polite" className="pointer-events-auto rounded-lg bg-white/95 px-3 py-2 text-sm text-neutral-800 shadow-[var(--shadow-float)]">
            {markerStatus?.zoomedOut ? (
              <span className="inline-flex items-center gap-1.5"><ZoomIn className="size-4" aria-hidden="true" /> Zoom in to see buildings</span>
            ) : markerStatus?.error ? (
              'Buildings could not be loaded'
            ) : markerStatus ? (
              knownOnly
                ? `${markerStatus.count} place${markerStatus.count === 1 ? '' : 's'} with known access in view`
                : `${markerStatus.count} place${markerStatus.count === 1 ? '' : 's'} in view · ${markerStatus.knownCount} with known access${markerStatus.truncated ? ' (first 400 shown — zoom in)' : ''}`
            ) : null}
          </div>
          <ul aria-label="Map key" className="pointer-events-auto flex flex-wrap gap-x-3 gap-y-1 rounded-lg bg-white/95 px-3 py-2 text-xs text-neutral-800 shadow-[var(--shadow-float)]">
            {(Object.keys(MARKER_STYLE) as TriState[]).map((k) => (
              <li key={k} className="flex items-center gap-1.5">
                {k === 'unknown' ? (
                  <span aria-hidden="true" className="mx-1 size-3 rounded-full border-2 border-white bg-[#8b8b93] ring-1 ring-black/25" />
                ) : (
                  <span aria-hidden="true" className="flex size-5 items-center justify-center rounded-full text-[11px] font-bold text-white" style={{ background: MARKER_STYLE[k].bg }}>
                    {MARKER_STYLE[k].glyph}
                  </span>
                )}
                {MARKER_STYLE[k].label}
              </li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  )
}
