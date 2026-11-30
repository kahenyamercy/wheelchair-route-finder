/**
 * Pure helpers for turn-by-turn navigation along a route that was fetched online.
 * Distances use a local flat projection, accurate to well under 1% over a few km.
 */
import type { Instruction, Obstacle } from './routing'

export interface RouteIndex {
  pts: [number, number][]      // projected metres
  cum: number[]                // cumulative distance at each vertex
  total: number
  steps: { text: string; name: string; startAlong: number; type: number }[]
  origin: { lat0: number; lng0: number; kx: number; ky: number }
  end: [number, number]
}

const R_LAT = 110_574
const R_LNG = 111_320

export function buildIndex(coords: number[][], instructions: Instruction[]): RouteIndex {
  const lat0 = coords[0][1]
  const lng0 = coords[0][0]
  const kx = Math.cos((lat0 * Math.PI) / 180) * R_LNG
  const ky = R_LAT
  const pts = coords.map(([lng, lat]) => [(lng - lng0) * kx, (lat - lat0) * ky] as [number, number])
  const cum = [0]
  for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
  const steps = instructions.map((s) => {
    const wp = (s as Instruction & { way_points?: number[] }).way_points
    const start = wp ? cum[Math.min(wp[0], cum.length - 1)] : 0
    return { text: s.instruction, name: s.name, startAlong: start, type: s.type }
  })
  return { pts, cum, total: cum[cum.length - 1], steps, origin: { lat0, lng0, kx, ky }, end: pts[pts.length - 1] }
}

export function project(index: RouteIndex, lat: number, lng: number): [number, number] {
  const { lat0, lng0, kx, ky } = index.origin
  return [(lng - lng0) * kx, (lat - lat0) * ky]
}

/** Where the user is along the route, and how far they are from it. */
export function locate(index: RouteIndex, lat: number, lng: number) {
  const [px, py] = project(index, lat, lng)
  let best = { along: 0, offRoute: Infinity }
  for (let i = 1; i < index.pts.length; i++) {
    const [ax, ay] = index.pts[i - 1]
    const [bx, by] = index.pts[i]
    const dx = bx - ax
    const dy = by - ay
    const len2 = dx * dx + dy * dy
    const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2))
    const d = Math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    if (d < best.offRoute) best = { along: index.cum[i - 1] + t * Math.sqrt(len2), offRoute: d }
  }
  return best
}

/** The next manoeuvre ahead of `along`, and the distance to it. */
export function nextManoeuvre(index: RouteIndex, along: number) {
  const i = index.steps.findIndex((s) => s.startAlong > along + 1)
  if (i === -1) return { stepIndex: index.steps.length - 1, distance: Math.max(0, index.total - along), arriving: true }
  return { stepIndex: i, distance: index.steps[i].startAlong - along, arriving: index.steps[i].type === 10 }
}

/** Obstacles between 5 m behind and `horizon` m ahead of the user. */
export function obstaclesAhead(obstacles: Obstacle[], along: number, horizon = 60) {
  return obstacles.filter((o) => o.along_m >= along - 5 && o.along_m - along <= horizon)
}

export function roundForSpeech(m: number) {
  if (m < 15) return 'Now'
  if (m < 100) return `In ${Math.round(m / 10) * 10} metres`
  if (m < 1000) return `In ${Math.round(m / 50) * 50} metres`
  return `In ${(m / 1000).toFixed(1)} kilometres`
}

/** ORS instructions start with a capital verb; make them read naturally after "In 40 metres,". */
export function spokenInstruction(distanceM: number, text: string) {
  const lead = roundForSpeech(distanceM)
  return `${lead}, ${text.charAt(0).toLowerCase()}${text.slice(1)}`
}

export function obstacleSpeech(o: Obstacle, distanceM: number) {
  const where = o.on_route ? '' : ' beside the route'
  const source = o.source === 'report' ? 'Reported' : 'Mapped'
  const what = o.label.replace(/ \(mapped in OpenStreetMap\)$/, '').toLowerCase()
  const when = distanceM < 15 ? 'here' : roundForSpeech(distanceM).replace(/^In/, 'in')
  return `Caution. ${source} ${what}${where}, ${when}.`
}

/** OpenRouteService instruction types → a turn direction for the arrow icon. */
export type TurnKind = 'left' | 'right' | 'sharp-left' | 'sharp-right' | 'slight-left' | 'slight-right' | 'straight'
  | 'roundabout' | 'u-turn' | 'arrive' | 'depart'

const TURN: Record<number, TurnKind> = {
  0: 'left', 1: 'right', 2: 'sharp-left', 3: 'sharp-right', 4: 'slight-left', 5: 'slight-right', 6: 'straight',
  7: 'roundabout', 8: 'roundabout', 9: 'u-turn', 10: 'arrive', 11: 'depart', 12: 'slight-left', 13: 'slight-right',
}

export function turnKind(type: number | undefined): TurnKind {
  return (type !== undefined && TURN[type]) || 'straight'
}
