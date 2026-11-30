import { Crosshair, LoaderCircle, MapPinned, Search, X } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { useBuildingSearch } from '../lib/buildings'
import { GeoError, getCurrentPosition } from '../lib/geolocation'
import type { Place } from '../lib/routing'

interface Props {
  label: string
  letter: 'A' | 'B'
  value: Place | null
  onChange: (p: Place | null) => void
  picking: boolean
  onPickOnMap: () => void
}

function useDebounced<T>(value: T, ms = 300) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

/** Choose a point by building search, current location or tapping the map. */
export function PlaceField({ label, letter, value, onChange, picking, onPickOnMap }: Props) {
  const id = useId()
  const [text, setText] = useState('')
  const [geo, setGeo] = useState<{ busy: boolean; error?: string }>({ busy: false })
  const q = useDebounced(text.trim())
  const search = useBuildingSearch({ q }, q.length >= 2 && !value)
  const options = search.data?.pages[0]?.results.slice(0, 5) ?? []

  async function useLocation() {
    setGeo({ busy: true })
    try {
      const fix = await getCurrentPosition()
      onChange({ lat: fix.lat, lng: fix.lng, label: 'Your location' })
      setGeo({ busy: false })
    } catch (err) {
      setGeo({ busy: false, error: err instanceof GeoError ? err.message : 'Could not find your location.' })
    }
  }

  return (
    <fieldset className="grid gap-2">
      <legend className="mb-1 flex items-center gap-2 text-sm font-semibold text-neutral-800">
        <span aria-hidden="true" className={`flex size-6 items-center justify-center rounded-full text-xs font-bold text-white ${letter === 'A' ? 'bg-brand-700' : 'bg-accent-600'}`}>
          {letter}
        </span>
        {label}
      </legend>

      {value ? (
        <div className="flex min-h-12 items-center gap-2 rounded-lg border border-brand-300 bg-brand-50 px-3">
          <span className="flex-1 truncate font-medium text-ink">{value.label}</span>
          <button type="button" onClick={() => { onChange(null); setText('') }}
            className="flex size-10 items-center justify-center rounded-full hover:bg-white" aria-label={`Clear ${label.toLowerCase()}`}>
            <X className="size-5" aria-hidden="true" />
          </button>
        </div>
      ) : (
        <>
          <label htmlFor={`${id}-q`} className="sr-only">{label}: search a building</label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-5 -translate-y-1/2 text-neutral-500" aria-hidden="true" />
            <input id={`${id}-q`} type="search" value={text} onChange={(e) => setText(e.target.value)}
              placeholder="Search a building" autoComplete="off" aria-describedby={`${id}-hint`}
              className="h-12 w-full rounded-lg border border-neutral-300 bg-white pl-10 pr-3 text-base focus:border-brand-500" />
          </div>
          {q.length >= 2 && (
            <div aria-live="polite">
              {search.isFetching && <p className="text-sm text-neutral-600">Searching…</p>}
              {search.isSuccess && options.length === 0 && <p className="text-sm text-neutral-600">No buildings match. Try the map instead.</p>}
              {options.length > 0 && (
                <ul className="card divide-y divide-neutral-200 overflow-hidden" aria-label={`${label} suggestions`}>
                  {options.map((b) => (
                    <li key={b.id}>
                      <button type="button" onClick={() => onChange({ ...b.location, label: b.name })}
                        className="flex min-h-12 w-full flex-col items-start px-3 py-2 text-left hover:bg-brand-50">
                        <span className="font-medium">{b.name}</span>
                        <span className="text-xs text-neutral-600">{b.category_label}{b.coverage_area ? ` · ${b.coverage_area.name}` : ''}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <div id={`${id}-hint`} className="flex flex-wrap gap-2">
            <button type="button" onClick={useLocation} className="btn min-h-11 border border-neutral-300 bg-white px-4 text-[15px] text-neutral-800 hover:bg-neutral-100">
              {geo.busy ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : <Crosshair className="size-4" aria-hidden="true" />}
              My location
            </button>
            <button type="button" onClick={onPickOnMap} aria-pressed={picking}
              className={`btn min-h-11 border px-4 text-[15px] ${picking ? 'border-info-700 bg-info-700 text-white' : 'border-neutral-300 bg-white text-neutral-800 hover:bg-neutral-100'}`}>
              <MapPinned className="size-4" aria-hidden="true" />
              {picking ? 'Tap the map…' : 'Choose on map'}
            </button>
          </div>
          {geo.error && <p role="alert" className="text-sm text-[#8c2a1f]">{geo.error}</p>}
        </>
      )}
    </fieldset>
  )
}
