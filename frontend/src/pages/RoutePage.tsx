import { ArrowDownUp, CircleAlert, Info, ListOrdered, Navigation, Route as RouteIcon, ShieldAlert, SlidersHorizontal, TriangleAlert, WifiOff } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { NavigationPanel, type Fix } from '../components/NavigationPanel'
import { useSearchParams } from 'react-router-dom'
import { PlaceField } from '../components/PlaceField'
import { PreferencesForm } from '../components/PreferencesForm'
import { RouteMap, type PickTarget } from '../components/map/RouteMap'
import { ApiError } from '../lib/api'
import { formatDistance } from '../lib/buildings'
import { formatDuration, parseLatLng, usePlanRoute, usePreferenceOptions, type Place, type Preferences, type RouteResult } from '../lib/routing'

const PREFS_KEY = 'wrf.route.preferences'

function loadPrefs(): Preferences | null {
  try {
    const raw = sessionStorage.getItem(PREFS_KEY)
    return raw ? (JSON.parse(raw) as Preferences) : null
  } catch {
    return null
  }
}
function savePrefs(p: Preferences) {
  try {
    sessionStorage.setItem(PREFS_KEY, JSON.stringify(p))
  } catch {
    /* storage unavailable: preferences stay in memory */
  }
}

function useOnline() {
  const [online, setOnline] = useState(typeof navigator === 'undefined' ? true : navigator.onLine !== false)
  useEffect(() => {
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => {
      window.removeEventListener('online', on)
      window.removeEventListener('offline', off)
    }
  }, [])
  return online
}

export function RoutePage() {
  const [params] = useSearchParams()
  const initialTo = useMemo(() => {
    const p = parseLatLng(params.get('to'))
    return p ? { ...p, label: params.get('toLabel')?.slice(0, 120) || 'Selected destination' } : null
  }, [params])

  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(initialTo)
  const [pick, setPick] = useState<PickTarget>(null)
  const [compare, setCompare] = useState(false)
  const options = usePreferenceOptions()
  const [prefs, setPrefs] = useState<Preferences | null>(loadPrefs)
  const plan = usePlanRoute()
  const online = useOnline()

  useEffect(() => {
    if (!prefs && options.data) setPrefs(options.data.defaults)
  }, [prefs, options.data])
  useEffect(() => {
    if (prefs) savePrefs(prefs)
  }, [prefs])

  const [navigating, setNavigating] = useState(false)
  const [userFix, setUserFix] = useState<Fix | null>(null)
  const startNavAfterPlan = useRef(false)
  const skipReset = useRef(false)

  // A new start, destination or setting makes the old result stale (except when re-planning mid-trip).
  const reset = plan.reset
  useEffect(() => {
    if (skipReset.current) {
      skipReset.current = false
      return
    }
    reset()
  }, [origin, destination, prefs, compare, reset])

  useEffect(() => {
    if (startNavAfterPlan.current && plan.data) {
      startNavAfterPlan.current = false
      setNavigating(plan.data.status === 'ok')
    }
  }, [plan.data])

  const onPosition = useCallback((f: Fix | null) => setUserFix(f), [])

  function replanFrom(fix: Fix) {
    if (!destination || !prefs) return
    const here = { lat: fix.lat, lng: fix.lng, label: 'Your location' }
    skipReset.current = true
    setOrigin(here)
    setNavigating(false)
    startNavAfterPlan.current = true
    plan.mutate({ origin: here, destination, preferences: prefs, compare: false })
  }

  const result: RouteResult | undefined = plan.data
  const ok = result?.status === 'ok' ? result : null

  function onPick(target: 'origin' | 'destination', lat: number, lng: number) {
    const place = { lat, lng, label: `Point on map (${lat.toFixed(5)}, ${lng.toFixed(5)})` }
    if (target === 'origin') setOrigin(place)
    else setDestination(place)
    setPick(null)
  }

  const canRoute = !!origin && !!destination && !!prefs && online && !plan.isPending

  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col lg:grid lg:h-[calc(100dvh-4rem)] lg:flex-none lg:grid-cols-[440px_1fr] lg:grid-rows-[minmax(0,1fr)]">
      <section aria-labelledby="route-title" className="order-2 flex flex-col gap-5 px-4 pb-8 pt-6 lg:order-1 lg:min-h-0 lg:overflow-y-auto lg:border-r lg:border-neutral-200 lg:px-7 lg:pt-8">
        <div>
          <p className="eyebrow">{navigating ? 'Navigating' : 'Route planner'}</p>
          <h1 id="route-title" className="mt-2 text-[32px] lg:text-[38px]">
            {navigating && destination ? `To ${destination.label}` : 'Plan a wheelchair route'}
          </h1>
        </div>

        {navigating && ok ? (
          <NavigationPanel result={ok} onPosition={onPosition} onReplan={replanFrom}
            onEnd={() => { setNavigating(false); setUserFix(null) }} />
        ) : (<>
        <form className="grid gap-4" onSubmit={(e) => {
          e.preventDefault()
          if (canRoute && origin && destination && prefs) plan.mutate({ origin, destination, preferences: prefs, compare })
        }}>
          <PlaceField label="From" letter="A" value={origin} onChange={setOrigin}
            picking={pick === 'origin'} onPickOnMap={() => setPick(pick === 'origin' ? null : 'origin')} />
          <div className="flex justify-center">
            <button type="button" onClick={() => { setOrigin(destination); setDestination(origin) }}
              disabled={!origin && !destination}
              className="btn min-h-10 px-3 text-sm text-brand-700 hover:bg-brand-50 disabled:opacity-40">
              <ArrowDownUp className="size-4" aria-hidden="true" /> Swap start and destination
            </button>
          </div>
          <PlaceField label="To" letter="B" value={destination} onChange={setDestination}
            picking={pick === 'destination'} onPickOnMap={() => setPick(pick === 'destination' ? null : 'destination')} />

          <details className="card group px-4 py-3">
            <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 font-semibold">
              <SlidersHorizontal className="size-5 text-brand-700" aria-hidden="true" />
              Wheelchair settings
              <span className="ml-auto text-sm font-normal text-neutral-600">
                {prefs ? `slope ≤ ${prefs.maximum_incline === 'any' ? 'any' : prefs.maximum_incline + '%'}` : ''}
              </span>
            </summary>
            <div className="pt-3">
              {options.data && prefs ? <PreferencesForm options={options.data} value={prefs} onChange={setPrefs} />
                : options.isError ? <p className="text-[#8c2a1f]">Settings could not be loaded.</p>
                : <p className="text-neutral-600">Loading settings…</p>}
              <p className="mt-3 text-xs text-neutral-600">Kept on this device for this session only.</p>
            </div>
          </details>

          <label className="flex min-h-11 items-start gap-3 text-[15px]">
            <input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} className="mt-1 size-5 accent-brand-600" />
            <span>Also show an ordinary walking route <span className="text-neutral-600">(for comparison only — not a wheelchair route)</span></span>
          </label>

          {!online && (
            <p role="status" className="flex gap-2 rounded-lg bg-accent-50 p-3 text-accent-700">
              <WifiOff className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> You are offline. Route planning needs an internet connection.
            </p>
          )}

          <button type="submit" className="btn-primary w-full" disabled={!canRoute}>
            <RouteIcon className="size-5" aria-hidden="true" />
            {plan.isPending ? 'Finding a wheelchair route…' : 'Find wheelchair route'}
          </button>
          {(!origin || !destination) && <p className="-mt-2 text-sm text-neutral-600">Choose a start and a destination first.</p>}
        </form>

        <div aria-live="polite">
          {plan.isError && (
            <p role="alert" className="flex gap-2 rounded-lg bg-danger-soft p-4 text-[#8c2a1f]">
              <CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
              {plan.error instanceof ApiError ? plan.error.message : 'Route planning failed. Please try again.'}
            </p>
          )}
          {result && <RouteResultPanel result={result} onStartNavigation={() => setNavigating(true)} />}
        </div>
        </>)}
      </section>

      <section aria-label="Map" className="relative order-1 h-[44dvh] min-h-[300px] border-b border-neutral-200 lg:order-2 lg:h-auto lg:border-b-0">
        <div className="absolute inset-0">
          <RouteMap origin={origin} destination={destination} result={ok} pick={pick} onPick={onPick}
            userPosition={navigating ? userFix : null} follow={navigating} />
        </div>
        {pick && (
          <p role="status" className="absolute left-1/2 top-3 z-[500] -translate-x-1/2 rounded-full bg-info-700 px-4 py-2 text-sm font-semibold text-white shadow-[var(--shadow-float)]">
            Tap the map to set the {pick === 'origin' ? 'start (A)' : 'destination (B)'}
          </p>
        )}
      </section>
    </div>
  )
}

function WarningList({ warnings }: { warnings: { kind: string; message: string }[] }) {
  if (!warnings.length) return null
  return (
    <section aria-labelledby="warn-title" className="mt-4">
      <h3 id="warn-title" className="text-lg">Things to know</h3>
      <ul className="mt-2 grid gap-2">
        {warnings.map((w, i) => (
          <li key={i} className="flex gap-2 rounded-lg bg-accent-50 p-3 text-[15px] text-accent-700">
            {w.kind.startsWith('barrier') ? <ShieldAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
              : <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />}
            <span>{w.message}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function RouteResultPanel({ result, onStartNavigation }: { result: RouteResult; onStartNavigation: () => void }) {
  if (result.status === 'no_route') {
    return (
      <div className="card p-5">
        <h2 className="text-2xl">No suitable wheelchair route found</h2>
        <p className="mt-2 text-neutral-800">{result.message}</p>
        {result.diagnosis && (
          <p className="mt-3 rounded-lg bg-info-50 p-3 text-[15px] text-info-800">
            <span className="font-semibold">{result.diagnosis === 'settings' ? 'Your limits blocked it. ' : 'The map has no step-free path. '}</span>
            {result.suggestions[0]}
          </p>
        )}
        <p className="mt-2 text-sm text-neutral-700">We do not switch to ordinary walking directions, because they may include steps or kerbs you cannot use.</p>
        <h3 className="mt-4 text-lg">You could try</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px] text-neutral-800">
          {(result.diagnosis ? result.suggestions.slice(1) : result.suggestions).map((s) => <li key={s}>{s}</li>)}
        </ul>
        <WarningList warnings={result.warnings} />
      </div>
    )
  }

  const r = result.route
  const c = result.comparison
  return (
    <div className="grid gap-4">
      <button type="button" onClick={onStartNavigation} className="btn-primary w-full">
        <Navigation className="size-5" aria-hidden="true" /> Start navigation with voice
      </button>
      <div className="card p-5">
        <p className="eyebrow">Suggested wheelchair route</p>
        <dl className="mt-3 grid grid-cols-2 gap-4">
          <div>
            <dt className="text-sm text-neutral-600">Distance</dt>
            <dd className="font-serif text-3xl">{formatDistance(r.distance_m)}</dd>
          </div>
          <div>
            <dt className="text-sm text-neutral-600">Estimated time</dt>
            <dd className="font-serif text-3xl">{formatDuration(r.duration_s)}</dd>
          </div>
          {r.ascent_m != null && (
            <div className="col-span-2 text-sm text-neutral-700">
              Climb about {Math.round(r.ascent_m)} m, descend about {Math.round(r.descent_m ?? 0)} m (estimated)
            </div>
          )}
        </dl>
        <p className="mt-4 flex gap-2 rounded-lg bg-info-50 p-3 text-sm text-info-800">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {result.disclaimer}
        </p>
        <WarningList warnings={result.warnings} />
        <section aria-labelledby="applied-title" className="mt-4">
          <h3 id="applied-title" className="text-lg">Settings used</h3>
          <ul className="mt-1 list-disc pl-5 text-[15px] text-neutral-800">
            {result.restrictions_applied.map((s) => <li key={s}>{s}</li>)}
            <li>
              {result.barriers.avoided.length} reported barrier{result.barriers.avoided.length === 1 ? '' : 's'} avoided
              {result.barriers.not_avoided.length > 0 && `, ${result.barriers.not_avoided.length} could not be avoided`}
            </li>
          </ul>
        </section>
      </div>

      <section aria-labelledby="obs-title" className="card p-5">
        <h3 id="obs-title" className="flex items-center gap-2 text-lg">
          <ShieldAlert className="size-5 text-accent-700" aria-hidden="true" /> Obstacles along this route
        </h3>
        {(result.obstacles ?? []).length === 0 ? (
          <p className="mt-2 text-[15px] text-neutral-700">
            None known. That does not mean there are none: many obstacles have not been reported or mapped yet.
          </p>
        ) : (
          <ol className="mt-2 divide-y divide-neutral-200">
            {result.obstacles.map((o) => (
              <li key={o.reference} className="flex items-start justify-between gap-3 py-2.5 text-[15px]">
                <span>
                  <span className="font-medium">{o.label}</span>
                  <span className="block text-xs text-neutral-600">
                    {o.source === 'report' ? `Reported by a user · ${o.reference}` : 'From OpenStreetMap'}
                    {o.on_route ? ' · on the route' : ` · ${Math.round(o.distance_from_route_m)} m beside the route`}
                  </span>
                </span>
                <span className="shrink-0 text-neutral-600">{formatDistance(o.along_m)} from start</span>
              </li>
            ))}
          </ol>
        )}
      </section>

      {c && (
        <div className="card border-dashed p-5">
          <h3 className="text-lg">Comparison: ordinary walking route</h3>
          <p className="mt-1 text-sm font-medium text-accent-700">{c.label}</p>
          {c.available ? (
            <dl className="mt-3 grid grid-cols-2 gap-3 text-[15px]">
              <div><dt className="text-neutral-600">Walking distance</dt><dd className="font-semibold">{formatDistance(c.distance_m)}</dd></div>
              <div><dt className="text-neutral-600">Walking time</dt><dd className="font-semibold">{formatDuration(c.duration_s)}</dd></div>
              <div className="col-span-2 text-neutral-700">
                The wheelchair route is {formatDistance(Math.abs(c.difference.distance_m))} {c.difference.distance_m >= 0 ? 'longer' : 'shorter'}.
                Shown on the map as a grey dotted line. {c.restrictions}
              </div>
            </dl>
          ) : <p className="mt-2 text-neutral-700">{c.message}</p>}
        </div>
      )}

      {r.instructions.length > 0 && (
        <section aria-labelledby="steps-title" className="card p-5">
          <h3 id="steps-title" className="flex items-center gap-2 text-lg"><ListOrdered className="size-5 text-brand-700" aria-hidden="true" /> Directions</h3>
          <ol className="mt-2 divide-y divide-neutral-200">
            {r.instructions.map((s, i) => (
              <li key={i} className="flex justify-between gap-3 py-2.5 text-[15px]">
                <span>{s.instruction}</span>
                {s.distance_m > 0 && <span className="shrink-0 text-neutral-600">{formatDistance(s.distance_m)}</span>}
              </li>
            ))}
          </ol>
        </section>
      )}
      <p className="text-xs text-neutral-600">{result.provider.attribution}</p>
    </div>
  )
}
