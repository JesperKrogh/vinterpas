// Exercise content from GET /api/content (content/pas.json). The texts come
// from that file in the current language, not from locales/, so a coach can
// edit them without a deploy. Cached in memory for the session.

import { get } from '../api'
import { getLocale } from '../i18n'

export type L10n = { da: string; en: string }
export interface Exercise {
  id: string; name: L10n; how: L10n; easier: L10n; harder: L10n; trains: L10n; why: L10n
  animation?: string | null; video_url?: string | null
}
export interface PasContent {
  format: { work_s: number; rest_s: number; rounds_standard: number; rounds_learning: number }
  warmup: Record<string, L10n>
  cooldown: Record<string, L10n>
  pas: Record<string, { title: L10n; exercises: Exercise[] }>
  types: {
    A: { minutes: { short: number; normal: number } }
    B: { minutes: { short: number; normal: number } }
    long: { minutes: number; options: { da: string[]; en: string[] } }
    micro: { minutes: number }
    bonus: { minutes: { min: number; max: number }; ideas?: { da: string[]; en: string[] } }
  } & Record<string, any>
  /** "min 3, normalt 10, max 15 min" – shown wherever the time per pas is mentioned. */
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
