import { Crosshair, LoaderCircle, MapPinned, Search, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { ApiStatus } from '../components/ApiStatus'
import { NairobiMap, boundsOf, type MapFocus } from '../components/map/NairobiMap'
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

export function HomePage() {
  const areas = useCoverageAreas()
  const [focus, setFocus] = useState<MapFocus>()
  const [userFix, setUserFix] = useState<GeoFix | null>(null)
  const [locate, setLocate] = useState<LocateState>({ kind: 'idle' })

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
    <div className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col lg:grid lg:h-[calc(100dvh-4rem)] lg:grid-cols-[420px_1fr]">
      {/* ------------------------------------------------------------ Panel */}
      <section aria-labelledby="home-title" className="order-2 flex flex-col gap-6 px-4 pb-6 pt-6 lg:order-1 lg:overflow-y-auto lg:border-r lg:border-neutral-200 lg:px-8 lg:pt-10">
        <div>
          <p className="eyebrow">{areas.data?.length ? areas.data.map((a) => a.name).join(' · ') : 'Nairobi metro'}</p>
          <h1 id="home-title" className="mt-3 text-[34px] lg:text-[44px]">Know the way before you go.</h1>
          <p className="mt-3 text-lg leading-relaxed text-neutral-700">
            Check how accessible a building is, then plan a wheelchair route around known barriers.
          </p>
        </div>

        <div>
          <label htmlFor="building-search" className="mb-2 block text-sm font-semibold text-neutral-800">
            Search buildings
          </label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-neutral-500" aria-hidden="true" />
            <input
              id="building-search"
              type="search"
              disabled
              aria-describedby="building-search-help"
              placeholder="e.g. KICC, Sarit Centre"
              className="h-14 w-full rounded-lg border border-neutral-300 bg-neutral-50 pl-12 pr-4 text-base placeholder:text-neutral-500 disabled:cursor-not-allowed"
            />
          </div>
          <p id="building-search-help" className="mt-2 text-sm text-neutral-600">
            Building search opens once buildings are imported from OpenStreetMap (next phase).
          </p>
        </div>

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
                    <span className="flex-1">
                      <span className="block font-serif text-lg">{area.name}</span>
                      <span className="block text-sm text-neutral-600">{area.city} · show on map</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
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
          <NairobiMap areas={areas.data ?? []} focus={focus} userFix={userFix} />
        </div>
      </section>
    </div>
  )
}
