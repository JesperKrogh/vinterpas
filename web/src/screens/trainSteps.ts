// The steps of a guided pas ("Træn nu", plan section 2). Pure and DOM-free, so the e2e suite
// can import it directly and check that every pas adds up to the minutes the app promises
// (A/B 5.5 or 9, langt pas 13.5, mikropas 3). Times come from content/pas.json (`format`).

import type { L10n, PasContent } from './pasContent'
import { phaseBlock } from './phase'

export type TrainKind = 'A' | 'B' | 'long' | 'micro' | 'bonus'
export type StepType = 'warmup' | 'work' | 'switch' | 'cooldown'

export interface Step {
  type: StepType
  /** The station (exercise id) for work steps, and for switch steps the station that comes next. */
  exerciseId?: string
  seconds: number
  /** 1-based number of the work step among all work steps ("Station 3 af 12"). */
  station?: number
  /** 1-based round (work and switch steps of rounds); mikropas has none. */
  round?: number
  /** Warm-up / stretch steps: their own name, text and animation. */
  info?: { id: string; name: L10n; how: L10n; animation: string | null }
}

/** Warm-up and stretch are 60 s each in A/B (see content/pas.json); the long pas scales them x1.5. */
export const WARMUP_S = 60
export const COOLDOWN_S = 60
export const LONG_SCALE = 1.5
/** Mikropas: 3 stations of 45 s work + 15 s switch = 3 min. */
export const MICRO_STATION_S = 45
export const MICRO_STATIONS = 3

export interface BuildOptions {
  /** The pas the stations come from (A or B). Langt pas and mikropas build on one of them. */
  base?: 'A' | 'B'
  /** Mikropas: the chosen stations (exercise ids). Default: the first three of the base pas. */
  micro?: string[]
}

/** Number of rounds for a pas type and a chosen length (A/B: 5½ min = 1 round, else 2; long: 3). */
export function roundsFor(kind: TrainKind, minutes: number, c: Pick<PasContent, 'format'>): number {
  if (kind === 'long') return 3
  if (kind === 'A' || kind === 'B') return minutes < 7 ? c.format.rounds_learning : c.format.rounds_standard
  return 0
}

/** Warm-up or stretch as steps: from the content's step list (long pas x1.5), else one text step. */
function phaseSteps(type: 'warmup' | 'cooldown', c: Pick<PasContent, 'warmup' | 'cooldown'>, base: 'A' | 'B', scale: number): Step[] {
  const block = phaseBlock((type === 'warmup' ? c.warmup : c.cooldown)?.[base])
  if (!block) return [{ type, seconds: (type === 'warmup' ? WARMUP_S : COOLDOWN_S) * scale }]
  return block.steps.map(st => ({
    type, seconds: st.seconds * scale, info: { id: st.id, name: st.name, how: st.how, animation: st.animation },
  }))
}

/**
 * The step list for one guided pas. Bonus has no timer, so it gets no steps.
 * A/B: warm-up (60 s), then rounds x stations x (switch 15 s + work 20 s), then stretch (60 s):
 * 5.5 min for 1 round, 9 min for 2. Langt pas: warm-up and stretch x1.5, 3 rounds = 13.5 min.
 * Every work step is preceded by a switch step that names it ("Næste: ..."); the stretch follows the last
 * station directly. Mikropas: 3 x (switch 15 s + work 45 s) = 3 min, no warm-up or stretch.
 */
export function buildSteps(kind: TrainKind, minutes: number, c: Pick<PasContent, 'format' | 'pas' | 'warmup' | 'cooldown'>, o: BuildOptions = {}): Step[] {
  if (kind === 'bonus') return []
  const base = kind === 'A' || kind === 'B' ? kind : (o.base ?? 'A')
  const exercises = c.pas[base]?.exercises ?? []
  const switchS = c.format.switch_s
  if (kind === 'micro') {
    const ids = (o.micro?.length ? o.micro : exercises.map(e => e.id)).slice(0, MICRO_STATIONS)
    return ids.flatMap((id, i): Step[] => [
      { type: 'switch', exerciseId: id, seconds: switchS, station: i + 1 },
      { type: 'work', exerciseId: id, seconds: MICRO_STATION_S, station: i + 1 },
    ])
  }
  const rounds = roundsFor(kind, minutes, c)
  const scale = kind === 'long' ? LONG_SCALE : 1
  const steps: Step[] = phaseSteps('warmup', c, base, scale)
  let station = 0
  for (let r = 0; r < rounds; r++) {
    for (const e of exercises) {
      station++
      steps.push({ type: 'switch', exerciseId: e.id, seconds: switchS, station, round: r + 1 })
      steps.push({ type: 'work', exerciseId: e.id, seconds: c.format.work_s, station, round: r + 1 })
    }
  }
  steps.push(...phaseSteps('cooldown', c, base, scale))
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
