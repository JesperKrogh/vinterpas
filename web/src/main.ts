// Boot: styles → /api/me (session, locale, env, server time) → router.

import './style/tokens.css'
import './style/base.css'
import './style/components.css'

import { onUnauthorized } from './api'
import { reauthAsAdmin } from './adminMode'
import { applyLocale, getLocale, onLocaleChange } from './i18n'
import { navigate, rerender, startRouter } from './router'
import { captureInstallPrompt } from './offline/pwa'
import { startSync } from './offline/sync'
import { clearMe, getMe, loadMe } from './state'
import { trackScreens } from './screens/lastScreen'

const REFRESH_AFTER_MS = 5 * 60 * 1000

async function boot(): Promise<void> {
  captureInstallPrompt() // the browser's install offer comes early; keep it for the install screen
  const root = document.getElementById('app')
  if (!root) return
  applyLocale(getLocale()) // sets <html lang> from the device choice before anything renders
  await loadMe()
  // The PWA starts at /?source=pwa (manifest). /api/me has seen it now; drop it from the URL.
  if (new URLSearchParams(location.search).get('source') === 'pwa') {
    history.replaceState(null, '', location.pathname + location.hash)
  }

  onUnauthorized(code => {
    // An admin whose role is over 1 hour old: renew it via the main site and come back here.
    if (code === 'reauth_required') return reauthAsAdmin(location.pathname + location.search)
    clearMe()
    navigate('/', { replace: true })
  })
  onLocaleChange(() => rerender())

  // An installed PWA can sit in the background for days: when it comes back,
  // refresh /api/me (new week, new tour, revoked device) and re-render.
  let hiddenAt = 0
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') { hiddenAt = Date.now(); return }
    if (hiddenAt && Date.now() - hiddenAt > REFRESH_AFTER_MS) {
      const before = getMe().principal.kind
      void loadMe().then(me => (me.principal.kind !== before ? navigate('/', { replace: true }) : rerender()))
    }
  })

  trackScreens()
  startRouter(root)
  startSync() // sends sessions that were saved offline (offline/sync.ts)
  registerServiceWorker()
}

/** The service worker only exists in the production build (the Vite dev server has no /sw.js). */
function registerServiceWorker(): void {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  // Wait for the page to finish loading so the worker's install doesn't compete with the first screen.
  // boot() is async, so `load` may already have fired.
  const register = () => navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(err => console.warn('service worker', err))
  if (document.readyState === 'complete') register()
  else window.addEventListener('load', register, { once: true })
}

void boot()
