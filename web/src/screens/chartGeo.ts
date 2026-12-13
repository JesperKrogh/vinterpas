// Geometry for the sea chart (Søkort): land shapes, the sailed route and the
// position of the club boat.
//
// The API gives each port an x,y in a 1000×700 map (an equirectangular
// projection of its lat/lon, see api/vinterpas/seed.py). The land outlines
// below are hand-simplified lat/lon outlines projected the same way, so the
// ports land on the coast. A tour the app doesn't know gets only sea and the
// route; the chart still works, it is just less pretty.

export interface Pt { x: number; y: number }
/** A point on the route with the nautical miles sailed when the boat is there. */
export interface Sample extends Pt { nm: number }

export interface ChartPort {
  seq: number
  name: string
  cumulative_nm: number
  x: number
  y: number
  reached: boolean
}

type LatLon = [number, number]
type Extent = [LatLon, LatLon]
export type Side = 'l' | 'r' | 't' | 'b'

interface TourGeo {
  extent: Extent
  /** Land masses as lat/lon rings. `island` rings get a little shoreline glow. */
  land: LatLon[][]
  /** Waypoints on the leg that ENDS at port `seq`, so the route keeps to open water. */
  legs: Record<number, LatLon[]>
  /** Label placement per port seq: side plus an optional nudge in px. */
  labels: Record<number, [Side, number?, number?]>
}

const VEN: TourGeo = {
  extent: [[55.70, 12.52], [55.95, 12.80]],
  land: [
    // Zealand's Øresund coast (west edge of the map)
    [[55.60, 12.40], [55.60, 12.66], [55.66, 12.67], [55.69, 12.64], [55.70, 12.60], [55.72, 12.586], [55.74, 12.585],
     [55.77, 12.588], [55.81, 12.575], [55.85, 12.57], [55.885, 12.55], [55.92, 12.535], [55.96, 12.52], [56.0, 12.5], [56.0, 12.40]],
    // The Scanian coast (top right corner)
    [[56.1, 12.62], [56.05, 12.69], [55.95, 12.77], [55.90, 12.80], [55.87, 12.83], [55.75, 12.93], [55.6, 13.0], [55.6, 13.2], [56.1, 13.2]],
    // Ven
    [[55.903, 12.652], [55.9005, 12.6575], [55.893, 12.665], [55.889, 12.69], [55.897, 12.72], [55.912, 12.73],
     [55.924, 12.722], [55.929, 12.698], [55.927, 12.672], [55.918, 12.658]],
  ],
  legs: {
    1: [],
    2: [[55.79, 12.625], [55.86, 12.625]],
    3: [[55.928, 12.635], [55.947, 12.69], [55.94, 12.745]],
    4: [[55.89, 12.765], [55.84, 12.72], [55.78, 12.665]],
  },
  labels: { 1: ['l', 0, -12], 2: ['l'], 3: ['r'], 4: ['l', 0, 24] },
}

const SJAELLAND: TourGeo = {
  extent: [[54.93, 10.80], [56.20, 12.80]],
  land: [
    // Zealand
    [[56.036, 12.61], [56.09, 12.46], [56.125, 12.31], [56.11, 12.2], [56.075, 12.07], [56.03, 11.99], [55.975, 11.855],
     [55.965, 11.77], [56.0, 11.62], [56.01, 11.45], [56.0, 11.38], [56.0, 11.26], [55.93, 11.30], [55.83, 11.30],
     [55.78, 11.22], [55.74, 10.87], [55.70, 10.92], [55.678, 11.07], [55.60, 11.10], [55.45, 11.10], [55.33, 11.13],
     [55.25, 11.29], [55.20, 11.25], [55.19, 11.45], [55.15, 11.65], [55.05, 11.85], [54.995, 11.90], [55.05, 11.97],
     [55.12, 12.05], [55.20, 12.15], [55.23, 12.30], [55.25, 12.385], [55.31, 12.45], [55.37, 12.38], [55.43, 12.25],
     [55.46, 12.19], [55.52, 12.22], [55.61, 12.35], [55.63, 12.50], [55.63, 12.66], [55.69, 12.64], [55.71, 12.60],
     [55.73, 12.585], [55.77, 12.59], [55.85, 12.57], [55.885, 12.55], [55.96, 12.53]],
    // Scania
    [[56.3, 12.40], [56.2, 12.55], [56.05, 12.69], [55.87, 12.83], [55.75, 12.93], [55.6, 13.0], [55.5, 13.2], [56.3, 13.2]],
    // Funen (west edge)
    [[55.2, 10.5], [55.31, 10.79], [55.45, 10.82], [55.6, 10.85], [55.7, 10.5]],
    // Møn (south edge)
    [[54.92, 12.05], [55.0, 12.15], [55.05, 12.4], [54.98, 12.55], [54.90, 12.55]],
  ],
  legs: {},
  labels: {},
}

const GEOS: Record<string, TourGeo> = { 'ven-rundt': VEN, 'sjaelland-rundt': SJAELLAND }

/** Same projection as the API: lat/lon → 1000×700, aspect kept, 60 px margin. */
function project([lat, lon]: LatLon, extent: Extent): Pt {
  const [[lat0, lon0], [lat1, lon1]] = extent
  const k = Math.cos(((lat0 + lat1) / 2) * Math.PI / 180)
  const w = 1000, hh = 700, pad = 60
  const spanX = (lon1 - lon0) * k, spanY = lat1 - lat0
  const scale = Math.min((w - 2 * pad) / spanX, (hh - 2 * pad) / spanY)
  const offX = (w - spanX * scale) / 2
  const offY = (hh - spanY * scale) / 2
  return { x: offX + (lon - lon0) * k * scale, y: offY + (lat1 - lat) * scale }
}

export interface Route {
  /** Dense points along the route, `nm` rising from 0 to the last port. */
  samples: Sample[]
  /** SVG path data for land masses (already projected). */
  land: string[]
  labelHints: Record<number, [Side, number?, number?]>
}

const dist = (a: Pt, b: Pt) => Math.hypot(a.x - b.x, a.y - b.y)

/** Uniform Catmull-Rom point between p1 and p2 (p0 and p3 are the neighbours), u in 0..1. */
function catmull(p0: Pt, p1: Pt, p2: Pt, p3: Pt, u: number): Pt {
  const u2 = u * u, u3 = u2 * u
  const f = (a: number, b: number, c: number, d: number) =>
    0.5 * ((2 * b) + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u2 + (-a + 3 * b - 3 * c + d) * u3)
  return { x: f(p0.x, p1.x, p2.x, p3.x), y: f(p0.y, p1.y, p2.y, p3.y) }
}

/**
 * Build the sailed route for a tour: start at KØS (the last port), visit the
 * ports in order, round off the corners with a smooth curve, and tag every
 * point with the nautical miles sailed so the boat can be placed at any `nm`.
 */
export function buildRoute(tourKey: string, ports: ChartPort[]): Route {
  const geo = GEOS[tourKey]
  const sorted = [...ports].sort((a, b) => a.seq - b.seq)
  if (!sorted.length) return { samples: [], land: [], labelHints: {} }
  const finish = sorted[sorted.length - 1]
  const controls: Sample[] = [{ x: finish.x, y: finish.y, nm: 0 }]
  for (const port of sorted) {
    const prev = controls[controls.length - 1]
    const wps = (geo?.legs[port.seq] ?? []).map(ll => project(ll, geo!.extent))
    const chain: Pt[] = [prev, ...wps, port]
    let total = 0
    for (let i = 1; i < chain.length; i++) total += dist(chain[i - 1], chain[i])
    let run = 0
    for (let i = 1; i < chain.length; i++) {
      run += dist(chain[i - 1], chain[i])
      const nm = i === chain.length - 1 ? port.cumulative_nm : prev.nm + (port.cumulative_nm - prev.nm) * (total ? run / total : 1)
      controls.push({ x: chain[i].x, y: chain[i].y, nm })
    }
  }
  const samples: Sample[] = [controls[0]]
  for (let i = 0; i < controls.length - 1; i++) {
    const p0 = controls[Math.max(0, i - 1)], p1 = controls[i], p2 = controls[i + 1], p3 = controls[Math.min(controls.length - 1, i + 2)]
    for (let s = 1; s <= 14; s++) {
      const u = s / 14
      const p = catmull(p0, p1, p2, p3, u)
      samples.push({ x: p.x, y: p.y, nm: p1.nm + (p2.nm - p1.nm) * u })
    }
  }
  const land = (geo?.land ?? []).map(ring => 'M' + ring.map(ll => { const p = project(ll, geo!.extent); return `${p.x.toFixed(1)} ${p.y.toFixed(1)}` }).join('L') + 'Z')
  return { samples, land, labelHints: geo?.labels ?? {} }
}

/** Where the boat is after `nm` nautical miles (clamped to the route). */
export function positionAt(samples: Sample[], nm: number): Pt {
  if (!samples.length) return { x: 0, y: 0 }
  if (nm <= 0) return samples[0]
  for (let i = 1; i < samples.length; i++) {
    if (samples[i].nm >= nm) {
      const a = samples[i - 1], b = samples[i]
      const span = b.nm - a.nm
      const u = span > 0 ? (nm - a.nm) / span : 1
      return { x: a.x + (b.x - a.x) * u, y: a.y + (b.y - a.y) * u }
    }
  }
  return samples[samples.length - 1]
}

/** The part of the route that is already sailed, as SVG path data. */
export function sailedPath(samples: Sample[], nm: number): string {
  if (!samples.length || nm <= 0) return ''
  const pts: Pt[] = []
  for (const s of samples) {
    if (s.nm > nm) break
    pts.push(s)
  }
  pts.push(positionAt(samples, nm))
  return 'M' + pts.map(p => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('L')
}

export function fullPath(samples: Sample[]): string {
  return samples.length ? 'M' + samples.map(p => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('L') : ''
}
