import L from 'leaflet'
import { useEffect, useMemo, useState } from 'react'
import { Marker, Popup, useMap, useMapEvents } from 'react-leaflet'
import { Link } from 'react-router-dom'
import { useMarkers, type TriState } from '../../lib/buildings'
import { stepFreeText } from '../AccessBadges'

export const MIN_MARKER_ZOOM = 15

// Symbol + colour + text (title, popup, legend): never colour alone.
export const MARKER_STYLE: Record<TriState, { glyph: string; bg: string; label: string }> = {
  yes: { glyph: '✓', bg: '#2f8a5c', label: 'Step-free entrance' },
  limited: { glyph: '~', bg: '#a83400', label: 'Partly step-free' },
  no: { glyph: '✕', bg: '#c0392b', label: 'Not step-free' },
  unknown: { glyph: '?', bg: '#52525b', label: 'Not recorded yet' },
}

const iconCache = new Map<TriState, L.DivIcon>()
function iconFor(state: TriState) {
  if (!iconCache.has(state)) {
    const s = MARKER_STYLE[state]
    // Places nobody has rated yet are small, quiet dots so the places we know about stand out.
    const size = state === 'unknown' ? 16 : 30
    iconCache.set(state, L.divIcon({
      className: state === 'unknown' ? 'building-marker unknown' : 'building-marker',
      html: `<span style="background:${s.bg}" aria-hidden="true">${s.glyph}</span>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
      popupAnchor: [0, -size / 2 + 1],
    }))
  }
  return iconCache.get(state)!
}

function bboxOf(map: L.Map): string | null {
  if (map.getZoom() < MIN_MARKER_ZOOM) return null
  const b = map.getBounds()
  return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((n) => n.toFixed(5)).join(',')
}

export interface MarkerStatus {
  zoomedOut: boolean
  count: number
  knownCount: number
  truncated: boolean
  loading: boolean
  error: boolean
}

export function BuildingMarkers({ category, known = false, onStatus }: { category?: string; known?: boolean; onStatus?: (s: MarkerStatus) => void }) {
  const map = useMap()
  const [bbox, setBbox] = useState<string | null>(() => bboxOf(map))
  useMapEvents({ moveend: () => setBbox(bboxOf(map)) })
  const { data, isFetching, isError } = useMarkers(bbox, category, known)

  useEffect(() => {
    onStatus?.({ zoomedOut: bbox === null, count: data?.count ?? 0, knownCount: data?.known_count ?? 0, truncated: !!data?.truncated, loading: isFetching, error: isError })
  }, [bbox, data, isFetching, isError, onStatus])

  const markers = useMemo(() => (bbox ? data?.results ?? [] : []), [bbox, data])
  return (
    <>
      {markers.map((m) => (
        <Marker
          key={m.id}
          position={[m.lat, m.lng]}
          icon={iconFor(m.step_free)}
          zIndexOffset={m.step_free === 'unknown' ? 0 : 1000}
          title={`${m.name} — ${stepFreeText(m.step_free)}`}
          alt={`${m.name} — ${stepFreeText(m.step_free)}`}
          keyboard
        >
          <Popup>
            <p className="m-0 text-xs font-semibold uppercase tracking-wide text-brand-600">{m.category_label}</p>
            <p className="m-0 mt-1 font-serif text-base text-ink">{m.name}</p>
            <p className="m-0 mt-1 text-sm text-neutral-700">
              <span aria-hidden="true">{MARKER_STYLE[m.step_free].glyph} </span>
              {MARKER_STYLE[m.step_free].label}
            </p>
            <Link to={`/buildings/${m.id}`} className="mt-2 inline-block font-semibold text-brand-700 underline">
              View accessibility details
            </Link>
            {m.step_free === 'unknown' && (
              <Link to={`/buildings/${m.id}#rate`} className="mt-1 block font-semibold text-accent-700 underline">
                Know this place? Rate it
              </Link>
            )}
          </Popup>
        </Marker>
      ))}
    </>
  )
}
