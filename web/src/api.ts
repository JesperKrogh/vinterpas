// Fetch wrapper for the Vinterpas API.
// - Always sends `X-Requested-With: vinterpas` (the API's CSRF check, contract §4).
// - JSON in/out; errors become ApiError with the API's `{error, message}`
//   (`message` is an i18n key the UI can show with t()).
// - 401 means the session or child device is gone: we notify the app shell,
//   which resets to the landing page.

export type PrincipalKind = 'anon' | 'guardian' | 'child' | 'youth'

export interface Principal {
  kind: PrincipalKind
  is_admin: boolean
  /** Has the admin role, but the main site hasn't confirmed it in the last hour. */
  admin_stale?: boolean
  is_trainer: boolean
  user_id: string | null
  participant_id: string | null
  family_id: string | null
  first_name: string | null
  via: 'sso' | 'child_device' | 'picture_code' | null
}

export interface TourWeek {
  seq: number
  label: string
  label_da?: string
  label_en?: string
  first_day: string
  last_day: string
  days_left?: number
}

export interface Tour {
  id: string
  key: string
  name: string
  name_da?: string
  name_en?: string
  start_date: string
  end_date: string
  /** Until this day, sessions can be dated back to the tour start (user story 14). */
  backfill_until?: string | null
  is_pilot: boolean
  features: Record<string, boolean>
  week: TourWeek | null
}

export interface Env {
  app_env: 'local' | 'test' | 'prod' | string
  auth_mode: 'dev' | 'cookie' | string
  /** open: anyone (AUTH_MODE=dev); admin: test site, admins only; off: no /dev routes. */
  dev_login?: 'open' | 'admin' | 'off'
  fake_now: string | null
  now: string
  today: string
}

export interface Me {
  principal: Principal
  locale: 'da' | 'en'
  env: Env
  tour: Tour | null
  harbour_stay: { next_tour: { name: string; start_date: string } } | null
  needs_onboarding: boolean
  family: { id: string; display_name: string } | null
  version: string
  /** 'tour' | 'harbour_stay' | 'before_first_tour' | 'after_last_tour' */
  mode?: string
  login_url?: string
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    /** i18n key from the API (e.g. "errors.not_allowed"), or a generic one */
    public messageKey: string,
    public body: unknown = null,
  ) {
    super(`${status} ${code}`)
    this.name = 'ApiError'
  }
  /** True for network failures (offline, DNS, server unreachable). */
  get isNetwork(): boolean {
    return this.status === 0
  }
}

type Query = Record<string, string | number | boolean | null | undefined>
export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Query
  signal?: AbortSignal
  /** Don't trigger the global 401 handler (used by /api/me and dev login). */
  allow401?: boolean
}

let unauthorizedHandler: ((code: string | null) => void) | null = null
/** The app shell registers what happens on 401 (reset to landing). */
export function onUnauthorized(fn: (code: string | null) => void): void {
  unauthorizedHandler = fn
}

function withQuery(path: string, query?: Query): string {
  if (!query) return path
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null) qs.set(k, String(v))
  const s = qs.toString()
  return s ? `${path}${path.includes('?') ? '&' : '?'}${s}` : path
}

/** Call the API and parse JSON. Throws ApiError on HTTP errors and network failures. */
export async function api<T = unknown>(path: string, opts: RequestOptions = {}): Promise<T> {
  const method = opts.method ?? (opts.body === undefined ? 'GET' : 'POST')
  const headers: Record<string, string> = { 'X-Requested-With': 'vinterpas', Accept: 'application/json' }
  let body: BodyInit | undefined
  if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  let res: Response
  try {
    res = await fetch(withQuery(path, opts.query), { method, headers, body, credentials: 'same-origin', signal: opts.signal })
  } catch (err) {
    if ((err as Error)?.name === 'AbortError') throw err
    throw new ApiError(0, 'network', 'common.error.offline')
  }
  const isJson = (res.headers.get('Content-Type') || '').includes('application/json')
  const data: any = isJson ? await res.json().catch(() => null) : null
  if (!res.ok) {
    if (res.status === 401 && !opts.allow401) unauthorizedHandler?.(data && typeof data.error === 'string' ? data.error : null)
    const code = (data && typeof data.error === 'string') ? data.error : `http_${res.status}`
    // Fallback keys live in locales/*/errors.json (the API's error texts).
    const fallback = res.status === 401 ? 'errors.not_logged_in'
      : res.status === 403 ? 'errors.forbidden'
      : res.status === 404 ? 'errors.not_found'
      : res.status === 429 ? 'errors.rate_limited'
      : res.status >= 500 ? 'errors.server_error' : 'errors.http_error'
    const key = (data && typeof data.message === 'string' && data.message) ? data.message : fallback
    throw new ApiError(res.status, code, key, data)
  }
  return data as T
}

export const get = <T = unknown>(path: string, query?: Query, opts: RequestOptions = {}) => api<T>(path, { ...opts, method: 'GET', query })
export const post = <T = unknown>(path: string, body: unknown = {}, opts: RequestOptions = {}) => api<T>(path, { ...opts, method: 'POST', body })
export const patch = <T = unknown>(path: string, body: unknown = {}, opts: RequestOptions = {}) => api<T>(path, { ...opts, method: 'PATCH', body })
export const put = <T = unknown>(path: string, body: unknown = {}, opts: RequestOptions = {}) => api<T>(path, { ...opts, method: 'PUT', body })
export const del = <T = unknown>(path: string, body?: unknown, opts: RequestOptions = {}) => api<T>(path, { ...opts, method: 'DELETE', body })

// ── Typed calls owned by the foundation ─────────────────────────────────────

/** True when running as an installed PWA (or started from its icon: start_url has ?source=pwa). */
export function isPwa(): boolean {
  return new URLSearchParams(location.search).get('source') === 'pwa'
    || window.matchMedia?.('(display-mode: standalone)').matches
    || (navigator as any).standalone === true
}

/** GET /api/me. Sends source=pwa from the installed app, so the API can flag PWA use per family (spec 10). */
export const fetchMe = () => get<Me>('/api/me', isPwa() ? { source: 'pwa' } : undefined, { allow401: true })
export const saveLocale = (locale: 'da' | 'en') => post<unknown>('/api/locale', { locale }, { allow401: true })

/** Full-page navigation to the main site's login (cookie mode) or the dev login. */
export function loginUrl(next = '/'): string {
  const safeNext = next.startsWith('/') && !next.startsWith('//') ? next : '/'
  return `/auth/login?next=${encodeURIComponent(safeNext)}`
}

/** A redirect target from the API: a same-origin path or an https URL, else '/'. */
export function safeRedirect(value: unknown): string {
  if (typeof value !== 'string') return '/'
  const v = value.replace(/[\t\n\r]/g, '').trim()
  if (v.startsWith('/') && !v.startsWith('//') && !v.startsWith('/\\')) return v
  if (/^https:\/\//i.test(v)) return v
  return '/'
}

/**
 * End the Vinterpas session, then follow the API's redirect (the main site's
 * logout when AUTH_LOGOUT_URL is set, else the landing page).
 */
export async function logout(): Promise<void> {
  let target = '/'
  try {
    const res = await api<{ redirect?: string }>('/auth/logout', { method: 'POST', body: {}, allow401: true })
    target = safeRedirect(res?.redirect)
  } catch { /* the session may already be gone */ }
  try { localStorage.removeItem('vp_me'); localStorage.removeItem('vp_home') } catch { /* ignore */ }
  location.assign(target)
}
