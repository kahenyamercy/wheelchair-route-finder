import L from 'leaflet'
import type { Geometry } from 'geojson'
import { useEffect } from 'react'
import { Circle, GeoJSON, MapContainer, Marker, Polygon, Polyline, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import { useCoverageAreas } from '../../lib/queries'
import { NAIROBI_CENTER } from './NairobiMap'

export type DrawMode = 'none' | 'line' | 'polygon'

interface Props {
  point: { lat: number; lng: number } | null
  onPoint?: (lat: number, lng: number) => void
  /** Moderator geometry editing */
  drawMode?: DrawMode
  vertices?: [number, number][]
  onVertex?: (lat: number, lng: number) => void
  geometry?: Geometry | null
  bufferM?: number
  label: string
  zoom?: number
}

const PIN = L.divIcon({
  className: 'route-pin',
  html: '<span style="background:#a83400" aria-hidden="true">!</span>',
  iconSize: [34, 34],
  iconAnchor: [17, 17],
})

function Clicks({ onPoint, drawMode, onVertex }: Pick<Props, 'onPoint' | 'drawMode' | 'onVertex'>) {
  useMapEvents({
    click: (e) => {
      if (drawMode && drawMode !== 'none') onVertex?.(e.latlng.lat, e.latlng.lng)
      else onPoint?.(e.latlng.lat, e.latlng.lng)
    },
  })
  return null
}

function Recenter({ point, zoom }: { point: Props['point']; zoom: number }) {
  const map = useMap()
  useEffect(() => {
    if (point) map.setView([point.lat, point.lng], Math.max(map.getZoom(), zoom))
  }, [map, point, zoom])
  return null
}

/** Tap to place a point; for moderators, tap to draw a line or area. Coverage areas are outlined. */
export function PickMap({ point, onPoint, drawMode = 'none', vertices = [], onVertex, geometry, bufferM, label, zoom = 17 }: Props) {
  const areas = useCoverageAreas()
  return (
    <MapContainer center={point ? [point.lat, point.lng] : NAIROBI_CENTER} zoom={point ? zoom : 14} minZoom={11}
      className="h-full w-full" aria-label={label}>
      <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" maxZoom={19} />
      {areas.data?.map((a) => (
        <GeoJSON key={a.id} data={a.boundary} style={{ color: '#5e62a0', weight: 2, dashArray: '6 6', fillOpacity: 0.04 }} />
      ))}
      {geometry && <GeoJSON key={JSON.stringify(geometry)} data={geometry} style={{ color: '#a83400', weight: 5, fillOpacity: 0.25 }} />}
      {drawMode === 'line' && vertices.length > 0 && <Polyline positions={vertices} pathOptions={{ color: '#d44100', weight: 5, dashArray: '4 6' }} />}
      {drawMode === 'polygon' && vertices.length > 0 && <Polygon positions={vertices} pathOptions={{ color: '#d44100', weight: 3, dashArray: '4 6' }} />}
      {point && !geometry && bufferM ? (
        <Circle center={[point.lat, point.lng]} radius={bufferM} pathOptions={{ color: '#a83400', weight: 2, fillOpacity: 0.15 }} />
      ) : null}
      {point && <Marker position={[point.lat, point.lng]} icon={PIN} title="Reported spot" alt="Reported spot" keyboard />}
      <Clicks onPoint={onPoint} drawMode={drawMode} onVertex={onVertex} />
      <Recenter point={point} zoom={zoom} />
    </MapContainer>
  )
}
