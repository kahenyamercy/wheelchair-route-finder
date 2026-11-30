import { ArrowLeft, ArrowRight, ArrowUp, ArrowUpLeft, ArrowUpRight, CircleCheck, CornerUpLeft, CornerUpRight, Flag, LocateFixed, Repeat2, RotateCw, ShieldAlert, Square, TriangleAlert, Undo2, Volume2, VolumeX } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { formatDistance } from '../lib/buildings'
import { buildIndex, locate, nextManoeuvre, obstacleSpeech, obstaclesAhead, spokenInstruction, turnKind, type TurnKind } from '../lib/navigation'
import { formatDuration, type RouteOk } from '../lib/routing'
import { speak, speechSupported, stopSpeaking } from '../lib/speech'

export interface Fix {
  lat: number
  lng: number
  accuracy: number
}

interface Props {
  result: RouteOk
  onPosition: (fix: Fix | null) => void
  onReplan: (fix: Fix) => void
  onEnd: () => void
}

const TURN_ICON: Record<TurnKind, typeof ArrowUp> = {
  left: ArrowLeft, right: ArrowRight, 'sharp-left': CornerUpLeft, 'sharp-right': CornerUpRight,
  'slight-left': ArrowUpLeft, 'slight-right': ArrowUpRight, straight: ArrowUp, depart: ArrowUp,
  roundabout: RotateCw, 'u-turn': Undo2, arrive: Flag,
}

const ANNOUNCE_AHEAD_M = 60
const ANNOUNCE_NOW_M = 15
const OBSTACLE_WARN_M = 50
const OFF_ROUTE_M = 30
const ARRIVE_M = 20

type GpsState = { kind: 'waiting' } | { kind: 'ok' } | { kind: 'error'; message: string }

/**
 * Turn-by-turn guidance for a route already loaded from the server.
 * Position is used only on this device. Speech uses the phone's own voice.
 */
export function NavigationPanel({ result, onPosition, onReplan, onEnd }: Props) {
  const index = useMemo(() => buildIndex(result.route.geometry.coordinates, result.route.instructions), [result])
  const [muted, setMuted] = useState(!speechSupported())
  const [gps, setGps] = useState<GpsState>({ kind: 'waiting' })
  const [fix, setFix] = useState<Fix | null>(null)
  const [along, setAlong] = useState(0)
  const [offRoute, setOffRoute] = useState(false)
  const [arrived, setArrived] = useState(false)
  const [lastSpoken, setLastSpoken] = useState('')
  const announced = useRef(new Set<string>())
  const offCount = useRef(0)
  const mutedRef = useRef(muted)
  mutedRef.current = muted

  const say = useCallback((key: string, text: string, force = false) => {
    if (!force && announced.current.has(key)) return
    announced.current.add(key)
    setLastSpoken(text)
    if (!mutedRef.current) speak(text)
  }, [])

  // Keep the screen awake while navigating, where the browser allows it.
  useEffect(() => {
    let lock: { release: () => Promise<void> } | null = null
    const nav = navigator as Navigator & { wakeLock?: { request: (t: 'screen') => Promise<typeof lock> } }
    nav.wakeLock?.request('screen').then((l) => { lock = l }).catch(() => {})
    return () => { lock?.release().catch(() => {}) }
  }, [])

  useEffect(() => {
    if (!('geolocation' in navigator)) {
      setGps({ kind: 'error', message: 'This browser cannot share your location, so live guidance is not possible. You can still follow the directions list.' })
      return
    }
    say('start', `Starting navigation. ${result.route.instructions[0]?.instruction ?? ''}`.trim())
    const id = navigator.geolocation.watchPosition(
      (pos) => {
        const f = { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy }
        setFix(f)
        setGps({ kind: 'ok' })
        onPosition(f)
      },
      (err) => setGps({ kind: 'error', message: err.code === 1
        ? 'Location permission was declined, so live guidance is not possible. Allow location in your browser settings, or follow the directions list.'
        : 'Your location could not be found. Guidance will resume when the signal returns.' }),
      { enableHighAccuracy: true, maximumAge: 2000, timeout: 20000 },
    )
    return () => {
      navigator.geolocation.clearWatch(id)
      stopSpeaking()
      onPosition(null)
    }
  }, [result, say, onPosition])

  // React to each new position.
  useEffect(() => {
    if (!fix || arrived) return
    const pos = locate(index, fix.lat, fix.lng)
    setAlong(pos.along)

    const tolerance = Math.max(OFF_ROUTE_M, Math.min(fix.accuracy, 60))
    offCount.current = pos.offRoute > tolerance ? offCount.current + 1 : 0
    const isOff = offCount.current >= 2
    setOffRoute(isOff)
    if (isOff) {
      say(`off-${Math.round(pos.along / 50)}`, 'You appear to be off the route. You can plan again from here.')
      return
    }

    if (index.total - pos.along <= ARRIVE_M) {
      setArrived(true)
      say('arrived', 'You have arrived. Check the entrance before you go in.')
      return
    }

    const next = nextManoeuvre(index, pos.along)
    const step = index.steps[next.stepIndex]
    if (step) {
      if (next.distance <= ANNOUNCE_NOW_M) say(`now-${next.stepIndex}`, spokenInstruction(0, step.text))
      else if (next.distance <= ANNOUNCE_AHEAD_M) say(`ahead-${next.stepIndex}`, spokenInstruction(next.distance, step.text))
    }
    for (const o of obstaclesAhead(result.obstacles ?? [], pos.along, OBSTACLE_WARN_M)) {
      say(`obstacle-${o.reference}`, obstacleSpeech(o, Math.max(0, o.along_m - pos.along)))
    }
  }, [fix, index, arrived, result.obstacles, say])

  const next = nextManoeuvre(index, along)
  const step = index.steps[next.stepIndex]
  const remaining = Math.max(0, index.total - along)
  const remainingTime = result.route.duration_s * (index.total ? remaining / index.total : 0)
  const ahead = obstaclesAhead(result.obstacles ?? [], along, OBSTACLE_WARN_M)

  return (
    <section aria-labelledby="nav-title" className="grid gap-4">
      <h2 id="nav-title" className="sr-only">Navigation</h2>
      <p className="sr-only" aria-live="assertive">{lastSpoken}</p>

      {gps.kind === 'waiting' && (
        <p role="status" className="flex items-center gap-2 rounded-lg bg-info-50 p-3 text-info-800">
          <LocateFixed className="size-5 animate-pulse" aria-hidden="true" /> Finding your position…
        </p>
      )}
      {gps.kind === 'error' && (
        <p role="alert" className="flex gap-2 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">
          <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> {gps.message}
        </p>
      )}

      {arrived ? (
        <div className="card flex items-start gap-3 p-5">
          <CircleCheck className="size-8 shrink-0 text-success" aria-hidden="true" />
          <div>
            <p className="font-serif text-2xl">You have arrived</p>
            <p className="mt-1 text-neutral-700">Check the entrance details before you go in.</p>
          </div>
        </div>
      ) : (
        <div className="rounded-[var(--radius-card)] bg-brand-800 p-5 text-white">
          <p className="text-sm font-semibold uppercase tracking-[0.12em] text-brand-200">
            {next.arriving ? 'Destination' : 'Next'}
          </p>
          <div className="mt-2 flex items-start gap-4">
            {(() => {
              const Icon = TURN_ICON[turnKind(step?.type)]
              return <Icon className="mt-1 size-9 shrink-0" aria-hidden="true" />
            })()}
            <div>
              <p className="font-serif text-4xl leading-none">{formatDistance(next.distance)}</p>
              <p className="mt-2 text-xl leading-snug">{step?.text ?? 'Follow the route'}</p>
            </div>
          </div>
        </div>
      )}

      {ahead.length > 0 && !arrived && (
        <ul className="grid gap-2" aria-label="Obstacles ahead">
          {ahead.map((o) => (
            <li key={o.reference} className="flex gap-2 rounded-lg bg-accent-50 p-3 font-medium text-accent-700">
              <ShieldAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
              {o.label}{o.on_route ? '' : ' (beside the route)'} — {formatDistance(Math.max(0, o.along_m - along))} ahead
            </li>
          ))}
        </ul>
      )}

      {offRoute && !arrived && fix && (
        <div role="alert" className="rounded-lg bg-accent-50 p-4 text-accent-700">
          <p className="font-semibold">You seem to be off the route.</p>
          <button type="button" onClick={() => onReplan(fix)} className="btn-primary mt-3 w-full">Plan again from here</button>
        </div>
      )}

      {!arrived && (
        <p className="text-[15px] text-neutral-700">
          {formatDistance(remaining)} · about {formatDuration(remainingTime)} left
        </p>
      )}

      <div className="grid grid-cols-3 gap-2">
        <button type="button" onClick={() => {
          if (muted) setMuted(false)
          else { setMuted(true); stopSpeaking() }
        }} aria-pressed={!muted} disabled={!speechSupported()}
          className="btn flex-col gap-1 border border-neutral-300 bg-white px-2 text-sm text-neutral-800 hover:bg-neutral-100">
          {muted ? <VolumeX className="size-5" aria-hidden="true" /> : <Volume2 className="size-5" aria-hidden="true" />}
          {muted ? 'Voice off' : 'Voice on'}
        </button>
        <button type="button" onClick={() => {
          const text = arrived ? 'You have arrived.' : spokenInstruction(next.distance, step?.text ?? 'Follow the route')
          setLastSpoken(text)
          if (!muted) speak(text)
        }} className="btn flex-col gap-1 border border-neutral-300 bg-white px-2 text-sm text-neutral-800 hover:bg-neutral-100">
          <Repeat2 className="size-5" aria-hidden="true" /> Repeat
        </button>
        <button type="button" onClick={onEnd}
          className="btn flex-col gap-1 border border-danger bg-white px-2 text-sm text-danger hover:bg-danger-soft">
          <Square className="size-5" aria-hidden="true" /> End
        </button>
      </div>
      {!speechSupported() && <p className="text-sm text-neutral-600">This browser cannot speak directions; they are shown on screen.</p>}
      <p className="text-xs text-neutral-600">
        Your location stays on this phone. Guidance follows the route loaded when you started; conditions may have changed.
      </p>
    </section>
  )
}
