// Translations (ADR-012): locales/{da,en}/<area>.json, merged at build time.
//
// Key format: `<area>.<path>` where <area> is the file name and <path> the
// nested keys inside it. `locales/da/common.json` = { "nav": { "home": "Hjem" } }
// is looked up as t('common.nav.home'). (A file may also wrap itself in a
// single top-level key equal to its area, or use flat dotted keys — both
// resolve to the same `<area>.<path>`.)
//
// Interpolation: "Hej {name}" with t(key, { name }).
// Plurals, two ways (use whichever reads best):
//  - inline: "{n|# uge|# uger} i træk" picks the first form when n === 1, else
//    the second; '#' is replaced by n → t('home.streak', { n: 3 }) = "3 uger i træk"
//  - as children { "weeks": { "one": "{count} uge", "other": "{count} uger" } }
//    (the API's convention, api/vinterpas/i18n.py) → t('home.weeks', { count: 3 })

import { parseDate } from './clock'
import { saveLocale } from './api'

export type Locale = 'da' | 'en'
export const LOCALES: Locale[] = ['da', 'en']
export const DEFAULT_LOCALE: Locale = 'da'
const STORAGE_KEY = 'vp_locale'
const CHOSEN_KEY = 'vp_locale_chosen'
const TZ = 'Europe/Copenhagen'

type Dict = Record<string, string>
type Json = { [k: string]: Json } | string | number | boolean | null | Json[]

const files = import.meta.glob('../../locales/*/*.json', { eager: true, import: 'default' }) as Record<string, Json>

function flatten(prefix: string, value: Json, out: Dict): void {
  if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
    for (const [k, v] of Object.entries(value)) flatten(prefix ? `${prefix}.${k}` : k, v, out)
  } else if (value !== null && value !== undefined) {
    out[prefix] = String(value)
  }
}

function buildDicts(): Record<Locale, Dict> {
  const dicts: Record<Locale, Dict> = { da: {}, en: {} }
  for (const [path, content] of Object.entries(files)) {
    const m = path.match(/locales\/(da|en)\/([^/]+)\.json$/)
    if (!m) continue
    const locale = m[1] as Locale
    const area = m[2]
    let body = content
    // Unwrap { "<area>": { ... } } files
    if (body && typeof body === 'object' && !Array.isArray(body)) {
      const keys = Object.keys(body)
      if (keys.length === 1 && keys[0] === area) body = (body as Record<string, Json>)[area]
    }
    const flat: Dict = {}
    flatten('', body, flat)
    for (const [k, v] of Object.entries(flat)) {
      dicts[locale][k.startsWith(`${area}.`) ? k : `${area}.${k}`] = v
    }
  }
  return dicts
}

const dicts = buildDicts()
let current: Locale = initialLocale()
const listeners = new Set<(l: Locale) => void>()

// Precedence: this device's choice (localStorage vp_locale, mirrored by the vp_locale cookie on
// the server) beats the family's saved language (the fallback for a fresh device), which beats
// the default (da). A click on DA|EN goes through setLocale(): it writes localStorage and the
// cookie (and the family locale for guardians/youth), so it survives reloads and logins.
function initialLocale(): Locale {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (stored === 'da' || stored === 'en') return stored
  } catch { /* private mode */ }
  return DEFAULT_LOCALE
}

export type Vars = Record<string, string | number | null | undefined>

/**
 * Translate a key. Falls back to Danish, then to the key itself (and warns in
 * dev), so a missing translation is visible but never crashes a screen.
 */
export function t(key: string, vars?: Vars): string {
  let s = lookup(key, vars)
  if (s === undefined) {
    if (import.meta.env.DEV) console.warn(`[i18n] missing key: ${key}`)
    return key
  }
  if (vars) s = interpolate(s, vars)
  return s
}

function lookup(key: string, vars?: Vars): string | undefined {
  const direct = dicts[current][key] ?? dicts.da[key]
  if (direct !== undefined) return direct
  // Plural keys with one/other children (the API's convention): chosen by `count` (or `n`).
  if (`${key}.other` in dicts[current] || `${key}.other` in dicts.da) {
    const n = Number(vars?.count ?? vars?.n)
    const form = n === 1 ? 'one' : 'other'
    return dicts[current][`${key}.${form}`] ?? dicts.da[`${key}.${form}`] ?? dicts[current][`${key}.other`] ?? dicts.da[`${key}.other`]
  }
  return undefined
}

/** True when the key exists (in the current locale or Danish). */
export function has(key: string): boolean {
  return lookup(key) !== undefined
}

/** t() with a fallback key, for keys built from API values (e.g. `dev.role.${role}`). */
export function tOr(key: string, fallback: string, vars?: Vars): string {
  return has(key) ? t(key, vars) : fallback
}

function interpolate(s: string, vars: Vars): string {
  // Plurals first: {n|one|other}
  s = s.replace(/\{(\w+)\|([^|{}]*)\|([^{}]*)\}/g, (_, name: string, one: string, other: string) => {
    const n = Number(vars[name])
    const form = n === 1 ? one : other
    return form.replace(/#/g, formatNumber(n))
  })
  return s.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const v = vars[name]
    if (v === undefined || v === null) return whole
    return typeof v === 'number' ? formatNumber(v) : v
  })
}

export function getLocale(): Locale {
  return current
}

/**
 * Switch language at once: updates <html lang>, remembers the choice on this
 * device and notifies listeners (the router re-renders). Doesn't touch the
 * server — used at boot to apply the locale /api/me returned. Use setLocale()
 * for a user's choice.
 */
export function applyLocale(locale: Locale): void {
  if (locale !== 'da' && locale !== 'en') locale = DEFAULT_LOCALE
  const changed = locale !== current
  current = locale
  document.documentElement.lang = locale
  if (changed) for (const fn of listeners) fn(locale)
}

/**
 * Change language everywhere: the UI re-renders at once and the choice is
 * saved on the family (or in a cookie for anonymous visitors) via
 * POST /api/locale. A failed save is ignored — the choice still holds on
 * this device (localStorage), so the switch works offline too.
 */
export function setLocale(locale: Locale): void {
  applyLocale(locale)
  // Only a click marks the language as chosen; an implicit one (Accept-Language) must never
  // overwrite the family's saved language at login.
  try { localStorage.setItem(STORAGE_KEY, locale); localStorage.setItem(CHOSEN_KEY, '1') } catch { /* ignore */ }
  saveLocale(locale).catch(() => { /* offline or API not up */ })
}

/** Subscribe to language changes. Returns an unsubscribe function. */
export function onLocaleChange(fn: (l: Locale) => void): () => void {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

/** BCP 47 tag for Intl. */
export function intlLocale(locale: Locale = current): string {
  return locale === 'da' ? 'da-DK' : 'en-GB'
}

// ── Formatting ───────────────────────────────────────────────────────────

/** Number with the locale's decimal separator ("12,5" / "12.5"). */
export function formatNumber(n: number, maxFractionDigits = 1): string {
  if (!Number.isFinite(n)) return ''
  return new Intl.NumberFormat(intlLocale(), { maximumFractionDigits: maxFractionDigits }).format(n)
}

export type DateStyle = 'short' | 'medium' | 'long' | 'weekday' | 'weekdayLong'

/**
 * Format a `YYYY-MM-DD` date (or ISO timestamp) in Copenhagen time:
 * short "18. dec." / "18 Dec", medium "18. dec. 2026", long "fredag 18. december",
 * weekday "fre. 18. dec." / "Fri 18 Dec", weekdayLong "fredag" / "Friday".
 */
export function formatDate(value: string, style: DateStyle = 'short'): string {
  const isDateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value)
  const d = isDateOnly ? parseDate(value) : new Date(value)
  const opts: Intl.DateTimeFormatOptions = { timeZone: isDateOnly ? 'UTC' : TZ }
  if (style === 'short') Object.assign(opts, { day: 'numeric', month: 'short' })
  else if (style === 'medium') Object.assign(opts, { day: 'numeric', month: 'short', year: 'numeric' })
  else if (style === 'long') Object.assign(opts, { weekday: 'long', day: 'numeric', month: 'long' })
  else if (style === 'weekday') Object.assign(opts, { weekday: 'short', day: 'numeric', month: 'short' })
  else Object.assign(opts, { weekday: 'long' })
  return new Intl.DateTimeFormat(intlLocale(), opts).format(d)
}

/** Time of day "17:00" for an ISO timestamp, in Copenhagen time. */
export function formatTime(iso: string): string {
  return new Intl.DateTimeFormat(intlLocale(), { timeZone: TZ, hour: '2-digit', minute: '2-digit' }).format(new Date(iso))
}

/** "16.–20. dec." / "16–20 Dec" for a date range (both `YYYY-MM-DD`). */
export function formatDateRange(first: string, last: string): string {
  const fmt = new Intl.DateTimeFormat(intlLocale(), { timeZone: 'UTC', day: 'numeric', month: 'short' })
  try {
    return fmt.formatRange(parseDate(first), parseDate(last))
  } catch {
    return `${fmt.format(parseDate(first))} – ${fmt.format(parseDate(last))}`
  }
}

/** Name of an ISO weekday (1 = Monday … 7 = Sunday), e.g. for anchor days. */
export function weekdayName(isoDow: number, style: 'long' | 'short' = 'long'): string {
  // 2024-01-01 was a Monday
  const d = new Date(Date.UTC(2024, 0, isoDow, 12))
  return new Intl.DateTimeFormat(intlLocale(), { timeZone: 'UTC', weekday: style }).format(d)
}

/**
 * A measurement week's label in the current language. The API sends both
 * `label_da`/`label_en` or a single `label` (already localised); prefer those.
 * Otherwise build it from the ISO weeks: "Uge 52", "Uge 53 + 1".
 */
export function formatWeekLabel(week: { label?: string; label_da?: string; label_en?: string; iso_weeks?: number[] }): string {
  const own = current === 'da' ? week.label_da : week.label_en
  if (own) return own
  if (week.label) return week.label
  if (week.iso_weeks?.length) return t('common.week_label', { week: week.iso_weeks.join(' + ') })
  return ''
}
