import { CircleMarker, MapContainer, TileLayer, Tooltip } from 'react-leaflet'
import type { BuildingDetail } from '../../lib/buildings'

/** Small static-feeling map of one building and its entrances. */
export function BuildingMiniMap({ building, selectedEntranceId }: { building: BuildingDetail; selectedEntranceId?: string }) {
  const { lat, lng } = building.location
  return (
    <MapContainer center={[lat, lng]} zoom={18} scrollWheelZoom={false} className="h-full w-full"
      aria-label={`Map showing ${building.name} and its entrances`}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      <CircleMarker center={[lat, lng]} radius={10} pathOptions={{ color: '#ffffff', weight: 3, fillColor: '#5e62a0', fillOpacity: 1 }}>
        <Tooltip>{building.name}</Tooltip>
      </CircleMarker>
      {building.entrances.map((e) => (
        <CircleMarker
          key={e.id}
          center={[e.location.lat, e.location.lng]}
          radius={e.id === selectedEntranceId ? 8 : 6}
          pathOptions={{ color: '#ffffff', weight: 2, fillColor: e.id === selectedEntranceId ? '#fc4e00' : '#71717a', fillOpacity: 1 }}
        >
          <Tooltip>{e.name}{e.id === selectedEntranceId ? ' (selected)' : ''}</Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
