import { describe, expect, it } from 'vitest'
import { buildIndex, locate, nextManoeuvre, obstacleSpeech, obstaclesAhead, roundForSpeech, spokenInstruction } from './navigation'
import type { Instruction, Obstacle } from './routing'

// An L-shaped route in central Nairobi: ~222 m east, then ~111 m north.
const COORDS = [[36.820, -1.288], [36.822, -1.288], [36.822, -1.287]]
const STEPS: Instruction[] = [
  { instruction: 'Head east on Test Street', name: 'Test Street', distance_m: 222, duration_s: 200, type: 11, way_points: [0, 1] },
  { instruction: 'Turn left onto the footway', name: '-', distance_m: 111, duration_s: 100, type: 0, way_points: [1, 2] },
  { instruction: 'Arrive at your destination', name: '-', distance_m: 0, duration_s: 0, type: 10, way_points: [2, 2] },
]
const idx = buildIndex(COORDS, STEPS)

describe('route progress', () => {
  it('measures the route', () => {
    expect(idx.total).toBeGreaterThan(325)
    expect(idx.total).toBeLessThan(340)
    expect(idx.steps.map((s) => Math.round(s.startAlong))).toEqual([0, 223, idx.total | 0])
  })

  it('locates a user on the route', () => {
    const p = locate(idx, -1.288, 36.821) // halfway along the first leg
    expect(p.along).toBeGreaterThan(105)
    expect(p.along).toBeLessThan(118)
    expect(p.offRoute).toBeLessThan(1)
  })

  it('measures how far off the route the user is', () => {
    const p = locate(idx, -1.2885, 36.821) // ~55 m south of the first leg
    expect(p.offRoute).toBeGreaterThan(50)
    expect(p.offRoute).toBeLessThan(60)
  })

  it('finds the next manoeuvre and its distance', () => {
    const n = nextManoeuvre(idx, 180)
    expect(STEPS[n.stepIndex].instruction).toBe('Turn left onto the footway')
    expect(Math.round(n.distance)).toBe(43)
    const last = nextManoeuvre(idx, 300)
    expect(last.arriving).toBe(true)
  })
})

describe('speech text', () => {
  it('rounds distances the way people say them', () => {
    expect(roundForSpeech(8)).toBe('Now')
    expect(roundForSpeech(43)).toBe('In 40 metres')
    expect(roundForSpeech(260)).toBe('In 250 metres')
    expect(roundForSpeech(1430)).toBe('In 1.4 kilometres')
    expect(spokenInstruction(43, 'Turn left onto the footway')).toBe('In 40 metres, turn left onto the footway')
  })

  it('warns about obstacles ahead, with their source', () => {
    const o: Obstacle = { source: 'report', kind: 'open_drainage', label: 'Open drainage', reference: 'BR-ABC234', permanence: 'temporary',
      location: { lat: -1.288, lng: 36.8215 }, distance_from_route_m: 2, along_m: 166, on_route: true }
    const kerb: Obstacle = { ...o, source: 'osm', kind: 'raised_kerb', label: 'Raised kerb (mapped in OpenStreetMap)', reference: 'node/9',
      along_m: 400, on_route: false }
    expect(obstaclesAhead([o, kerb], 120, 50)).toEqual([o])
    expect(obstaclesAhead([o, kerb], 170, 50)).toEqual([o]) // still announced just after passing
    expect(obstacleSpeech(o, 46)).toBe('Caution. Reported open drainage, in 50 metres.')
    expect(obstacleSpeech(kerb, 5)).toBe('Caution. Mapped raised kerb beside the route, here.')
  })
})

describe('turn icons', () => {
  it('maps OpenRouteService instruction types', async () => {
    const { turnKind } = await import('./navigation')
    expect([0, 1, 4, 6, 7, 9, 10, 13, 99].map(turnKind)).toEqual(
      ['left', 'right', 'slight-left', 'straight', 'roundabout', 'u-turn', 'arrive', 'slight-right', 'straight'])
  })
})
