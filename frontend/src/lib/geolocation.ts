export type GeoErrorKind = 'unsupported' | 'denied' | 'unavailable' | 'timeout'

export interface GeoFix {
  lat: number
  lng: number
  accuracy: number
}

export class GeoError extends Error {
  readonly kind: GeoErrorKind
  constructor(kind: GeoErrorKind, message: string) {
    super(message)
    this.kind = kind
  }
}

const MESSAGES: Record<GeoErrorKind, string> = {
  unsupported: 'This browser cannot share your location. You can still pick a point on the map.',
  denied: 'Location permission was declined. You can allow it in your browser settings, or pick a point on the map.',
  unavailable: 'Your location could not be found right now. Try again outdoors, or pick a point on the map.',
  timeout: 'Finding your location took too long. Try again, or pick a point on the map.',
}

/** One-shot position request. The position is used in the browser only and is not stored. */
export function getCurrentPosition(timeoutMs = 12000): Promise<GeoFix> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
      reject(new GeoError('unsupported', MESSAGES.unsupported))
      return
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy }),
      (err) => {
        const kind: GeoErrorKind = err.code === 1 ? 'denied' : err.code === 3 ? 'timeout' : 'unavailable'
        reject(new GeoError(kind, MESSAGES[kind]))
      },
      { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 30_000 },
    )
  })
}
