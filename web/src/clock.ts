// The app's notion of "now". The server is the single source of time
// (ADR-007): in local/test it may run on FAKE_NOW or an admin override, and
// the client must agree with it, or "today", the current week and the log
// sheet's date defaults would disagree with what the API scores.
// So we keep the offset between the server's `env.now` and this device's
// clock, and every "now" in the frontend goes through here.

const TZ = 'Europe/Copenhagen'

let offsetMs = 0
let fake = false

/**
 * Align the client clock with the server. Call with `/api/me`'s `env.now`
 * (ISO timestamp) every time /api/me is loaded. We store an offset rather
 * than a fixed time so a fake clock keeps ticking while the app is open.
 */
export function syncClock(serverNowIso: string | null | undefined, isFake = false): void {
  fake = isFake
  if (!serverNowIso) return
  const server = Date.parse(serverNowIso)
  if (!Number.isNaN(server)) offsetMs = server - Date.now()
}

/** Current time as the server sees it. Use instead of `new Date()`. */
export function now(): Date {
  return new Date(Date.now() + offsetMs)
}

/** True when the server runs on a fake clock (local/test). */
export function isFakeTime(): boolean {
  return fake
}

/**
 * Today's date in Europe/Copenhagen as `YYYY-MM-DD`. Dates in the API are
 * Copenhagen calendar dates, so we must not use the device's time zone
 * (a parent travelling abroad would otherwise log on the wrong day).
 */
export function today(): string {
  return copenhagenDate(now())
}

/** The Copenhagen calendar date of an instant, as `YYYY-MM-DD`. */
export function copenhagenDate(d: Date): string {
  // en-CA formats as YYYY-MM-DD
  return new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d)
}

/** Add whole days to a `YYYY-MM-DD` date (calendar arithmetic, no DST traps). */
export function addDays(isoDate: string, days: number): string {
  const d = parseDate(isoDate)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

/** Whole days from a to b (`YYYY-MM-DD`), b − a. */
export function daysBetween(a: string, b: string): number {
  return Math.round((parseDate(b).getTime() - parseDate(a).getTime()) / 86_400_000)
}

/** Parse `YYYY-MM-DD` as a UTC-noon Date, safe for formatting the calendar date anywhere. */
export function parseDate(isoDate: string): Date {
  const [y, m, d] = isoDate.slice(0, 10).split('-').map(Number)
  return new Date(Date.UTC(y, (m || 1) - 1, d || 1, 12))
}

/** ISO-8601 week number and week-year of a `YYYY-MM-DD` date. */
export function isoWeek(isoDate: string): { year: number; week: number } {
  const d = parseDate(isoDate)
  const dow = (d.getUTCDay() + 6) % 7 // Mon=0
  d.setUTCDate(d.getUTCDate() - dow + 3) // Thursday of this week
  const year = d.getUTCFullYear()
  const jan1 = Date.UTC(year, 0, 1, 12)
  const week = Math.floor((d.getTime() - jan1) / 86_400_000 / 7) + 1
  return { year, week }
}
