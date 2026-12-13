// Boot: styles → /api/me (session, locale, env, server time) → router.

import './style/tokens.css'
import './style/base.css'
import './style/components.css'

import { onUnauthorized } from './api'
import { applyLocale, getLocale, onLocaleChange } from './i18n'
import { navigate, rerender, startRouter } from './router'
import { clearMe, getMe, loadMe } from './state'

const REFRESH_AFTER_MS = 5 * 60 * 1000

async function boot(): Promise<void> {
  const root = document.getElementById('app')
  if (!root) return
  applyLocale(getLocale()) // sets <html lang> from the device choice before anything renders
  await loadMe()
  // The PWA starts at /?source=pwa (manifest). /api/me has seen it now; drop it from the URL.
  if (new URLSearchParams(location.search).get('source') === 'pwa') {
    history.replaceState(null, '', location.pathname + location.hash)
  }

  onUnauthorized(() => {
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

  startRouter(root)
}

void boot()
