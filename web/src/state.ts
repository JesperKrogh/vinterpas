// App-wide session state: the latest /api/me. Screens read it with getMe();
// the shell loads it at boot (main.ts) and after login/locale changes.
// The last good /api/me is cached on the device so the app still opens
// offline (a parent in a cellar gym can log a pas; the queue syncs later).

import { ApiError, fetchMe, type Me } from './api'
import { syncClock } from './clock'
import { applyLocale, getLocale } from './i18n'

const CACHE_KEY = 'vp_me'

let me: Me = anonymousMe()
let offline = false

export function anonymousMe(): Me {
  const nowIso = new Date().toISOString()
  return {
    principal: { kind: 'anon', is_admin: false, is_trainer: false, user_id: null, participant_id: null, family_id: null, first_name: null, via: null },
    locale: getLocale(),
    env: { app_env: import.meta.env.DEV ? 'local' : 'prod', auth_mode: import.meta.env.DEV ? 'dev' : 'cookie', fake_now: null, now: nowIso, today: nowIso.slice(0, 10) },
    tour: null,
    harbour_stay: null,
    needs_onboarding: false,
    family: null,
    version: '',
  }
}

export function getMe(): Me {
  return me
}

/** True when the last /api/me failed for network reasons and we use the cached copy. */
export function isOffline(): boolean {
  return offline
}

export function isLocalOrTest(m: Me = me): boolean {
  return m.env.app_env === 'local' || m.env.app_env === 'test'
}

function setMe(next: Me): void {
  me = next
  syncClock(next.env?.now, Boolean(next.env?.fake_now))
}

/**
 * Load /api/me. On a network failure fall back to the cached copy (offline
 * PWA); with no cache, an anonymous principal. Never throws.
 */
export async function loadMe(): Promise<Me> {
  try {
    const fresh = await fetchMe()
    offline = false
    setMe(fresh)
    try {
      if (fresh.principal.kind !== 'anon') localStorage.setItem(CACHE_KEY, JSON.stringify(fresh))
      else localStorage.removeItem(CACHE_KEY)
    } catch { /* storage full or private mode */ }
    // The server's choice (family locale → Accept-Language → da) wins at boot,
    // unless the visitor picked a language on this device while anonymous.
    if (fresh.locale === 'da' || fresh.locale === 'en') applyLocale(fresh.locale)
  } catch (err) {
    offline = err instanceof ApiError && err.isNetwork
    let cached: Me | null = null
    try { cached = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null') } catch { cached = null }
    setMe(offline && cached ? cached : anonymousMe())
  }
  return me
}

/** Forget the session locally (after 401 or logout). */
export function clearMe(): void {
  try { localStorage.removeItem(CACHE_KEY); localStorage.removeItem('vp_home') } catch { /* ignore */ }
  setMe(anonymousMe())
}
