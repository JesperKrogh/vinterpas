// The steps of a guided pas ("Træn nu", plan section 2). Pure and DOM-free, so the e2e suite
// can import it directly and check that every pas adds up to the minutes the app promises
// (A/B 6 or 10, langt pas 15, mikropas 3). Times come from content/pas.json (`format`).

import type { PasContent } from './pasContent'

export type TrainKind = 'A' | 'B' | 'long' | 'micro' | 'bonus'
export type StepType = 'warmup' | 'work' | 'rest' | 'cooldown'

export interface Step {
  type: StepType
  /** The station (exercise id) for work steps, and for rest steps the station that comes next. */
  exerciseId?: string
  seconds: number
  /** 1-based number of the work step among all work steps ("Station 3 af 12"). */
  station?: number
}

export const WARMUP_S = 60
export const COOLDOWN_S = 60
/** Langt pas: 3 rounds are 12 min, so warm-up and stretch get 90 s each to make the promised 15. */
export const LONG_WARMUP_S = 90
export const LONG_COOLDOWN_S = 90
export const MICRO_STATION_S = 60
export const MICRO_STATIONS = 3

export interface BuildOptions {
  /** The pas the stations come from (A or B). Langt pas and mikropas build on one of them. */
  base?: 'A' | 'B'
  /** Mikropas: the chosen stations (exercise ids). Default: the first three of the base pas. */
  micro?: string[]
}

/** Number of rounds for a pas type and a chosen length (A/B: 6 min = 1 round, else 2; long: 3). */
export function roundsFor(kind: TrainKind, minutes: number, c: Pick<PasContent, 'format'>): number {
  if (kind === 'long') return 3
  if (kind === 'A' || kind === 'B') return minutes <= 6 ? c.format.rounds_learning : c.format.rounds_standard
  return 0
}

/**
 * The step list for one guided pas. Bonus has no timer, so it gets no steps.
 * A/B: 60 s warm-up, rounds × stations × (work + rest), 60 s stretch. Langt pas: 90 s + 3 rounds + 90 s.
 * Mikropas: 3 stations × 60 s, no warm-up or stretch.
 */
export function buildSteps(kind: TrainKind, minutes: number, c: Pick<PasContent, 'format' | 'pas'>, o: BuildOptions = {}): Step[] {
  if (kind === 'bonus') return []
  const base = kind === 'A' || kind === 'B' ? kind : (o.base ?? 'A')
  const exercises = c.pas[base]?.exercises ?? []
  if (kind === 'micro') {
    const ids = (o.micro?.length ? o.micro : exercises.map(e => e.id)).slice(0, MICRO_STATIONS)
    return ids.map((id, i) => ({ type: 'work' as const, exerciseId: id, seconds: MICRO_STATION_S, station: i + 1 }))
  }
  const rounds = roundsFor(kind, minutes, c)
  const steps: Step[] = [{ type: 'warmup', seconds: kind === 'long' ? LONG_WARMUP_S : WARMUP_S }]
  let station = 0
  for (let r = 0; r < rounds; r++) {
    exercises.forEach((e, i) => {
      steps.push({ type: 'work', exerciseId: e.id, seconds: c.format.work_s, station: ++station })
      // The rest names what comes next: the next station, or (after the last one) the stretch.
      const next = exercises[i + 1] ?? (r + 1 < rounds ? exercises[0] : undefined)
      steps.push({ type: 'rest', exerciseId: next?.id, seconds: c.format.rest_s })
    })
  }
  steps.push({ type: 'cooldown', seconds: kind === 'long' ? LONG_COOLDOWN_S : COOLDOWN_S })
  return steps
}

/** Total length in seconds. */
export function totalSeconds(steps: Step[]): number {
  return steps.reduce((sum, s) => sum + s.seconds, 0)
}

/** Where we are after `elapsedS` seconds: the step index (steps.length = finished) and seconds left in it. */
export function positionAt(steps: Step[], elapsedS: number): { index: number; left: number; stepElapsed: number } {
  let t = Math.max(0, elapsedS)
  for (let i = 0; i < steps.length; i++) {
    if (t < steps[i].seconds) return { index: i, left: steps[i].seconds - t, stepElapsed: t }
    t -= steps[i].seconds
  }
  return { index: steps.length, left: 0, stepElapsed: 0 }
}

/** Seconds from the start until step `index` begins. */
export function startOf(steps: Step[], index: number): number {
  let t = 0
  for (let i = 0; i < index && i < steps.length; i++) t += steps[i].seconds
  return t
}
