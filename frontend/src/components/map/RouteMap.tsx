import L from 'leaflet'
import { useEffect } from 'react'
import { Circle, CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet'
import type { Place, RouteBarrier, RouteOk } from '../../lib/routing'
import { NAIROBI_CENTER } from './NairobiMap'

export type PickTarget = 'origin' | 'destination' | null

interface Props {
  origin: Place | null
  destination: Place | null
  result: RouteOk | null
  pick: PickTarget
  onPick: (target: 'origin' | 'destination', lat: number, lng: number) => void
  userPosition?: { lat: number; lng: number; accuracy: number } | null
  follow?: boolean
}

const pin = (text: string, bg: string) =>
  L.divIcon({
    className: 'route-pin',
    html: `<span style="background:${bg}" aria-hidden="true">${text}</span>`,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
  })
const START = pin('A', '#4a4e84')
const END = pin('B', '#d44100')
const AVOIDED = pin('✕', '#3f3f46')
const NEAR = pin('!', '#a83400')
const MAPPED = pin('⚠', '#513013')

function Follow({ position }: { position: { lat: number; lng: number } | null | undefined }) {
  const map = useMap()
  useEffect(() => {
    if (position) map.setView([position.lat, position.lng], Math.max(map.getZoom(), 18), { animate: false })
  }, [map, position])
  return null
}

function Picker({ pick, onPick }: Pick<Props, 'pick' | 'onPick'>) {
  const map = useMap()
  useMapEvents({ click: (e) => pick && onPick(pick, e.latlng.lat, e.latlng.lng) })
  useEffect(() => {
    map.getContainer().style.cursor = pick ? 'crosshair' : ''
  }, [map, pick])
  return null
}

function FitTo({ result, origin, destination }: Pick<Props, 'result' | 'origin' | 'destination'>) {
  const map = useMap()
  useEffect(() => {
    const pts: [number, number][] = result
      ? result.route.geometry.coordinates.map(([lng, lat]) => [lat, lng])
      : [origin, destination].filter((p): p is Place => !!p).map((p) => [p.lat, p.lng])
    if (pts.length === 1) map.setView(pts[0], Math.max(map.getZoom(), 16))
    if (pts.length > 1) map.fitBounds(L.latLngBounds(pts), { padding: [40, 40] })
  }, [map, result, origin, destination])
  return null
}

function barrierMarker(b: RouteBarrier, icon: L.DivIcon, note: string) {
  return (
    <Marker key={`${note}-${b.id}`} position={[b.location.lat, b.location.lng]} icon={icon}
      title={`${b.category_label} (${b.reference}) — ${note}`} alt={`${b.category_label} — ${note}`} keyboard>
      <Tooltip>{b.category_label} · {note}</Tooltip>
    </Marker>
  )
}

export function RouteMap({ origin, destination, result, pick, onPick, userPosition, follow }: Props) {
  const line = result?.route.geometry.coordinates.map(([lng, lat]) => [lat, lng] as [number, number])
  const compare = result?.comparison?.available
    ? result.comparison.geometry.coordinates.map(([lng, lat]) => [lat, lng] as [number, number])
    : null
  return (
    <MapContainer center={NAIROBI_CENTER} zoom={14} minZoom={11} className="h-full w-full" aria-label="Route map">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · Routing © <a href="https://openrouteservice.org">openrouteservice</a>'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      {compare && <Polyline positions={compare} pathOptions={{ color: '#71717a', weight: 4, dashArray: '2 8', opacity: 0.9 }} />}
      {line && (
        <>
          <Polyline positions={line} pathOptions={{ color: '#ffffff', weight: 9, opacity: 0.9 }} />
          <Polyline positions={line} pathOptions={{ color: '#1f8d98', weight: 5 }} />
        </>
      )}
      {result?.barriers.avoided.map((b) => barrierMarker(b, AVOIDED, 'avoided'))}
      {result?.barriers.not_avoided.map((b) => barrierMarker(b, NEAR, 'not avoided'))}
      {result?.barriers.near_route.map((b) => barrierMarker(b, NEAR, 'near the route'))}
      {result?.obstacles?.filter((o) => o.source === 'osm').map((o) => (
        <Marker key={o.reference} position={[o.location.lat, o.location.lng]} icon={MAPPED}
          title={`${o.label}${o.on_route ? ', on the route' : ', beside the route'}`} alt={o.label} keyboard>
          <Tooltip>{o.label}</Tooltip>
        </Marker>
      ))}
      {userPosition && (
        <>
          <Circle center={[userPosition.lat, userPosition.lng]} radius={Math.min(userPosition.accuracy, 80)}
            pathOptions={{ color: '#28adba', weight: 1, fillOpacity: 0.12 }} />
          <CircleMarker center={[userPosition.lat, userPosition.lng]} radius={10}
            pathOptions={{ color: '#ffffff', weight: 3, fillColor: '#186c74', fillOpacity: 1 }}>
            <Tooltip>You are here</Tooltip>
          </CircleMarker>
        </>
      )}
      {origin && <Marker position={[origin.lat, origin.lng]} icon={START} title={`Start: ${origin.label}`} alt="Start" keyboard />}
      {destination && (
        <Marker position={[destination.lat, destination.lng]} icon={END} title={`Destination: ${destination.label}`} alt="Destination" keyboard />
      )}
      <Picker pick={pick} onPick={onPick} />
      {follow ? <Follow position={userPosition} /> : <FitTo result={result} origin={origin} destination={destination} />}
    </MapContainer>
  )
}
