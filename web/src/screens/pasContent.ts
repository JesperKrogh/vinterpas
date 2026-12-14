// Exercise content from GET /api/content (content/pas.json). The texts come
// from that file in the current language, not from locales/, so a coach can
// edit them without a deploy. Cached in memory for the session.

import { get } from '../api'
import { getLocale } from '../i18n'

export type L10n = { da: string; en: string }
export interface Exercise {
  id: string; name: L10n; how: L10n; easier: L10n; harder: L10n; trains: L10n; why: L10n
  animation?: string | null; video_url?: string | null
  /** Second at which the switch-screen still is taken (the working pose). */
  still_s?: number
  /** Second at which the child is told to switch side/leg. */
  switch_at_s?: number
}
export interface PhaseStep { id: string; name: L10n; how: L10n; seconds: number; animation: string | null }
export interface PhaseBlock { summary: L10n; steps: PhaseStep[] }
export interface PasContent {
  format: { work_s: number; switch_s: number; rounds_standard: number; rounds_learning: number }
  /** Per pas (A/B): a block with steps; older content had just one text per pas. */
  warmup: Record<string, PhaseBlock | L10n>
  cooldown: Record<string, PhaseBlock | L10n>
  pas: Record<string, { title: L10n; focus?: L10n; exercises: Exercise[] }>
  types: {
    A: { minutes: { short: number; normal: number }; focus?: L10n }
    B: { minutes: { short: number; normal: number }; focus?: L10n }
    long: { minutes: number; options: { da: string[]; en: string[] } }
    micro: { minutes: number }
    bonus: { minutes: { min: number; max: number }; ideas?: { da: string[]; en: string[] } }
  } & Record<string, any>
  /** "min 3, normalt 9, max 13½ min" – shown wherever the time per pas is mentioned. */
  time_summary: { min: number; normal: number; max: number }
}

let cache: Promise<PasContent> | null = null

export function loadContent(): Promise<PasContent> {
  if (!cache) cache = get<PasContent>('/api/content').catch(err => { cache = null; throw err })
  return cache
}

/** The text in the current language, falling back to Danish. */
export function tx(v: L10n | undefined): string {
  return v ? (v[getLocale()] || v.da || '') : ''
}

/** Looks up "a"/"b" (any case) in the content. */
export function findPas(c: PasContent, id: string): { key: string; pas: PasContent['pas'][string] } | null {
  const key = id.toUpperCase()
  return c.pas[key] ? { key, pas: c.pas[key] } : null
}

// phaseBlock lives in phase.ts (no DOM/i18n imports), so the e2e suite can load trainSteps.ts.
export { phaseBlock } from './phase'

/** Web path of an animation file from content ("assets/animations/x.mp4" -> "/animations/x.mp4"). */
export function animationUrl(file: string): string {
  return `/animations/${file.replace(/^.*\//, '')}`
}
