import L from 'leaflet'
import { useEffect } from 'react'
import { Circle, CircleMarker, GeoJSON, MapContainer, TileLayer, Tooltip, useMap } from 'react-leaflet'
import type { GeoFix } from '../../lib/geolocation'
import type { CoverageArea } from '../../lib/queries'
import { BuildingMarkers, type MarkerStatus } from './BuildingMarkers'

/** Initial view: between Westlands and the CBD (Juja is one tap away in the area list). */
export const NAIROBI_CENTER: [number, number] = [-1.2775, 36.8155]

export interface MapFocus {
  /** Changing the key re-triggers the fly-to, even for the same target. */
  key: number
  bounds?: L.LatLngBoundsExpression
  point?: [number, number]
}

interface Props {
  areas: CoverageArea[]
  focus?: MapFocus
  userFix?: GeoFix | null
  category?: string
  knownOnly?: boolean
  onMarkerStatus?: (s: MarkerStatus) => void
}

function FocusController({ focus }: { focus?: MapFocus }) {
  const map = useMap()
  useEffect(() => {
    if (!focus) return
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (focus.bounds) map.flyToBounds(focus.bounds, { padding: [32, 32], animate: !reduce, duration: 0.6 })
    else if (focus.point) map.flyTo(focus.point, 17, { animate: !reduce, duration: 0.6 })
  }, [focus, map])
  return null
}

export function NairobiMap({ areas, focus, userFix, category, knownOnly, onMarkerStatus }: Props) {
  return (
    <MapContainer
      center={NAIROBI_CENTER}
      zoom={typeof window !== 'undefined' && window.innerWidth < 768 ? 13 : 14}
      minZoom={11}
      maxBounds={[[-1.50, 36.60], [-0.95, 37.20]]}  // Nairobi to Juja/Thika
      className="h-full w-full"
      aria-label="Map of the mapped areas: Nairobi CBD, Westlands and Juja"
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />

      {areas.map((area) => (
        <GeoJSON
          key={area.id}
          data={area.boundary}
          style={{ color: '#5e62a0', weight: 2, dashArray: '6 6', fillColor: '#7478b7', fillOpacity: 0.07 }}
        >
          <Tooltip permanent direction="center" className="area-label">{area.name}</Tooltip>
        </GeoJSON>
      ))}

      {userFix && (
        <>
          <Circle
            center={[userFix.lat, userFix.lng]}
            radius={Math.min(userFix.accuracy, 500)}
            pathOptions={{ color: '#28adba', weight: 1, fillOpacity: 0.12 }}
          />
          <CircleMarker
            center={[userFix.lat, userFix.lng]}
            radius={9}
            pathOptions={{ color: '#ffffff', weight: 3, fillColor: '#186c74', fillOpacity: 1 }}
          >
            <Tooltip>Your approximate location</Tooltip>
          </CircleMarker>
        </>
      )}

      <BuildingMarkers category={category} known={knownOnly} onStatus={onMarkerStatus} />
      <FocusController focus={focus} />
    </MapContainer>
  )
}

/** Leaflet bounds for a GeoJSON MultiPolygon. */
export function boundsOf(area: CoverageArea): L.LatLngBoundsExpression {
  return L.geoJSON(area.boundary).getBounds()
}
