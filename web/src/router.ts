// History-API router. Every route from the build contract §6 is registered
// here and points at one screen module in src/screens/. A screen module
// exports `render(root, params)`; it may return a cleanup function (or a
// promise of one) that runs before the next screen renders.
//
// Screen owners replace the screen file — they don't need to touch this
// table. Access rules are enforced here so a screen never renders for the
// wrong principal (the API enforces them again).

import { getMe, isLocalOrTest } from './state'
import { isAdminMode, isAdminPath, reauthAsAdmin, setAdminMode } from './adminMode'
import { t } from './i18n'
import { renderShell } from './shell'
import { closeAllSheets } from './ui/sheet'
import { setTitle } from './ui/topbar'
import type { TabKey } from './ui/tabbar'
import { emptyState, errorState, loadingState } from './ui/states'
import { button } from './ui/button'

export type Params = Record<string, string>
export type Cleanup = () => void
export type RenderResult = void | Cleanup | Promise<void | Cleanup>
export interface ScreenModule {
  render(root: HTMLElement, params: Params): RenderResult
}

/**
 * Who may open a route:
 * public = anyone · user = logged in (any kind) · adult = guardian or youth ·
 * guardian = guardian only · admin = is_admin · dev = local/test only
 */
export type Access = 'public' | 'user' | 'adult' | 'guardian' | 'admin' | 'dev'

interface Route {
  path: string
  load: () => Promise<ScreenModule>
  /** i18n key for the default top-bar title */
  title: string
  access: Access
  tab?: TabKey | null
  chrome?: 'app' | 'bare'
  /** Back target for sub-pages ('-1' = history back) */
  back?: string
  /** 'wide' = dashboard width on tablet/desktop (ADR-022); default is reading width */
  width?: 'wide'
}

const S = {
  landing: () => import('./screens/landing'),
  devlogin: () => import('./screens/devlogin'),
  devui: () => import('./screens/devui'),
  home: () => import('./screens/home'),
  homeChild: () => import('./screens/homeChild'),
  onboarding: () => import('./screens/onboarding'),
  invite: () => import('./screens/invite'),
  family: () => import('./screens/family'),
  settings: () => import('./screens/settings'),
  pairChild: () => import('./screens/pairChild'),
  install: () => import('./screens/install'),
  chart: () => import('./screens/chart'),
  badges: () => import('./screens/badges'),
  exercises: () => import('./screens/exercises'),
  exercise: () => import('./screens/exercise'),
  train: () => import('./screens/train'),
  help: () => import('./screens/help'),
  feedback: () => import('./screens/feedback'),
  bugReport: () => import('./screens/bugReport'),
  admin: () => import('./screens/admin'),
  adminPilot: () => import('./screens/adminPilot'),
  adminTour: () => import('./screens/adminTour'),
  adminInvites: () => import('./screens/adminInvites'),
  adminTime: () => import('./screens/adminTime'),
}

export const ROUTES: Route[] = [
  // '/' is resolved by principal in resolveHome()
  { path: '/velkommen', load: S.onboarding, title: 'common.screen.onboarding', access: 'guardian', chrome: 'bare' },
  { path: '/invite/:token', load: S.invite, title: 'common.screen.invite', access: 'public', chrome: 'bare' },
  { path: '/barn', load: S.pairChild, title: 'common.screen.pair_child', access: 'public', chrome: 'bare' },
  { path: '/kid', load: S.pairChild, title: 'common.screen.pair_child', access: 'public', chrome: 'bare' },
  { path: '/sokort', load: S.chart, title: 'common.nav.chart', access: 'user', tab: 'chart', width: 'wide' },
  { path: '/chart', load: S.chart, title: 'common.nav.chart', access: 'user', tab: 'chart', width: 'wide' },
  { path: '/maerker', load: S.badges, title: 'common.nav.badges', access: 'user', tab: 'badges', width: 'wide' },
  { path: '/badges', load: S.badges, title: 'common.nav.badges', access: 'user', tab: 'badges', width: 'wide' },
  { path: '/pas', load: S.exercises, title: 'common.nav.exercises', access: 'public', tab: 'exercises', width: 'wide' },
  { path: '/exercises', load: S.exercises, title: 'common.nav.exercises', access: 'public', tab: 'exercises', width: 'wide' },
  { path: '/pas/:pas', load: S.exercises, title: 'common.nav.exercises', access: 'public', tab: 'exercises', width: 'wide' },
  { path: '/pas/:pas/:exercise', load: S.exercise, title: 'common.screen.exercise', access: 'public', tab: 'exercises', back: '-1', width: 'wide' },
  // "Træn nu": the picker sits under the Træn tab; a session runs in focus mode (no tab bar).
  { path: '/traen', load: S.train, title: 'train.title', access: 'public', tab: 'exercises', width: 'wide' },
  { path: '/train', load: S.train, title: 'train.title', access: 'public', tab: 'exercises', width: 'wide' },
  { path: '/traen/:kind', load: S.train, title: 'train.title', access: 'public', chrome: 'bare' },
  { path: '/train/:kind', load: S.train, title: 'train.title', access: 'public', chrome: 'bare' },
  { path: '/familie', load: S.family, title: 'common.nav.family', access: 'guardian', tab: 'more', width: 'wide' },
  { path: '/family', load: S.family, title: 'common.nav.family', access: 'guardian', tab: 'more', width: 'wide' },
  { path: '/indstillinger', load: S.settings, title: 'common.nav.settings', access: 'adult', tab: 'more' },
  { path: '/settings', load: S.settings, title: 'common.nav.settings', access: 'adult', tab: 'more' },
  { path: '/hjaelp', load: S.help, title: 'common.nav.help', access: 'public', tab: 'more' },
  { path: '/help', load: S.help, title: 'common.nav.help', access: 'public', tab: 'more' },
  { path: '/installer', load: S.install, title: 'common.nav.install', access: 'public', tab: 'more' },
  { path: '/install', load: S.install, title: 'common.nav.install', access: 'public', tab: 'more' },
  { path: '/feedback', load: S.feedback, title: 'common.nav.feedback', access: 'adult', tab: 'more' },
  { path: '/fejl', load: S.bugReport, title: 'common.nav.bug', access: 'adult', tab: 'more' },
  { path: '/bug', load: S.bugReport, title: 'common.nav.bug', access: 'adult', tab: 'more' },
  { path: '/admin', load: S.admin, title: 'common.nav.admin', access: 'admin', tab: 'more' },
  { path: '/admin/pilot', load: S.adminPilot, title: 'common.screen.admin_pilot', access: 'admin', tab: 'more', back: '/admin', width: 'wide' },
  { path: '/admin/tur', load: S.adminTour, title: 'common.screen.admin_tour', access: 'admin', tab: 'more', back: '/admin', width: 'wide' },
  { path: '/admin/invitationer', load: S.adminInvites, title: 'common.screen.admin_invites', access: 'admin', tab: 'more', back: '/admin' },
  { path: '/admin/tid', load: S.adminTime, title: 'common.screen.admin_time', access: 'admin', tab: 'more', back: '/admin' },
  { path: '/dev/login', load: S.devlogin, title: 'dev.login.title', access: 'dev', tab: 'more' },
  { path: '/dev/ui', load: S.devui, title: 'dev.ui.title', access: 'dev', tab: 'more', width: 'wide' },
]

/** What '/' shows depends on who is looking. */
function resolveHome(): { route: Route } | { redirect: string } {
  const me = getMe()
  const p = me.principal
  if (p.kind === 'anon') return { route: { path: '/', load: S.landing, title: 'common.app_name', access: 'public', chrome: 'bare' } }
  if (p.kind === 'guardian' && me.needs_onboarding) return { redirect: '/velkommen' }
  // No family yet: start one (an admin sees this too, in user mode; the admin screens are a separate mode).
  if (p.kind === 'guardian' && !me.family) return { redirect: '/velkommen' }
  if (p.kind === 'child') return { route: { path: '/', load: S.homeChild, title: 'common.nav.home_child', access: 'user', tab: 'home', width: 'wide' } }
  // A young person (15+) gets the "Min uge" layout from home.ts, so the title matches it.
  return { route: { path: '/', load: S.home, title: p.kind === 'youth' ? 'common.nav.home_child' : 'common.nav.home', access: 'user', tab: 'home', width: 'wide' } }
}

function matchPath(pattern: string, path: string): Params | null {
  const a = pattern.split('/').filter(Boolean)
  const b = path.split('/').filter(Boolean)
  if (a.length !== b.length) return null
  const params: Params = {}
  for (let i = 0; i < a.length; i++) {
    if (a[i].startsWith(':')) {
      try { params[a[i].slice(1)] = decodeURIComponent(b[i]) } catch { return null }
    } else if (a[i] !== b[i]) return null
  }
  return params
}

function allowed(access: Access): boolean {
  const me = getMe()
  const p = me.principal
  switch (access) {
    case 'public': return true
    case 'user': return p.kind !== 'anon'
    case 'adult': return p.kind === 'guardian' || p.kind === 'youth'
    case 'guardian': return p.kind === 'guardian'
    case 'admin': return p.is_admin
    case 'dev': return isLocalOrTest(me) || import.meta.env.DEV
  }
}

// ── Navigation ───────────────────────────────────────────────────────────

let appRoot: HTMLElement
let cleanup: Cleanup | null = null
let navToken = 0

/** Go to an in-app path (pushState). Use { replace: true } for redirects. */
export function navigate(path: string, opts: { replace?: boolean } = {}): void {
  if (opts.replace) history.replaceState(null, '', path)
  else if (path !== location.pathname + location.search) history.pushState(null, '', path)
  void render({ scrollTop: true, focus: true })
}

/** Re-render the current route in place (after a language switch or /api/me refresh). */
export function rerender(): void {
  void render({ scrollTop: false, focus: false })
}

function isAppLink(a: HTMLAnchorElement): boolean {
  if (a.target && a.target !== '_self') return false
  if (a.hasAttribute('download') || a.dataset.reload !== undefined) return false
  if (a.origin !== location.origin) return false
  const p = a.pathname
  // Server routes: full page loads
  if (p.startsWith('/api/') || p.startsWith('/auth/') || p.startsWith('/animations/') || p.startsWith('/fonts/') || p.startsWith('/icons/')) return false
  if (p.startsWith('/dev/') && p !== '/dev/login' && p !== '/dev/ui') return false
  return true
}

/** Attach history + link handling and render the first screen. */
export function startRouter(root: HTMLElement): void {
  appRoot = root
  window.addEventListener('popstate', () => void render({ scrollTop: false, focus: true }))
  window.addEventListener('vp:navigate', (ev) => navigate(String((ev as CustomEvent).detail || '/')))
  document.addEventListener('click', (ev) => {
    if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return
    const a = (ev.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null
    if (!a || !isAppLink(a)) return
    if (a.getAttribute('href')?.startsWith('#')) return
    ev.preventDefault()
    navigate(a.pathname + a.search + a.hash)
  })
  void render({ scrollTop: false, focus: false })
}

async function render(o: { scrollTop: boolean; focus: boolean }): Promise<void> {
  const token = ++navToken
  closeAllSheets()
  if (cleanup) { try { cleanup() } catch { /* a screen's cleanup must not block navigation */ } cleanup = null }

  const path = location.pathname.replace(/\/+$/, '') || '/'
  let route: Route | null = null
  let params: Params = {}
  if (path === '/') {
    const r = resolveHome()
    if ('redirect' in r) return navigate(r.redirect, { replace: true })
    route = r.route
  } else {
    for (const candidate of ROUTES) {
      const m = matchPath(candidate.path, path)
      if (m) { route = candidate; params = m; break }
    }
  }

  if (!route) {
    const main = renderShell(appRoot, { chrome: 'app', tab: null, title: t('common.app_name') })
    setTitle(t('common.error.not_found_title'))
    main.append(emptyState({ art: 'anchored', title: t('common.error.not_found_title'), text: t('common.error.not_found'), action: button({ label: t('common.action.go_home'), href: '/', icon: 'home' }) }))
    return
  }

  if (!allowed(route.access)) {
    const me = getMe()
    if ((route.access === 'admin' || isAdminPath(path)) && me.principal.admin_stale) return reauthAsAdmin(path + location.search)
    // Not logged in → landing (remember where they wanted to go). Logged in → home.
    if (me.principal.kind === 'anon' && route.access !== 'dev') {
      sessionStorage.setItem('vp_next', path + location.search)
      return navigate('/', { replace: true })
    }
    return navigate('/', { replace: true })
  }

  // Admin mode follows the route: an admin opening /admin or /dev enters it, any other screen is user mode.
  const wantAdmin = getMe().principal.is_admin && isAdminPath(path)
  if (wantAdmin !== isAdminMode()) setAdminMode(wantAdmin)

  const title = t(route.title)
  const main = renderShell(appRoot, { chrome: route.chrome ?? 'app', tab: route.tab ?? null, title, back: route.back, width: route.width })
  setTitle(title)
  if (o.scrollTop) window.scrollTo(0, 0)

  // Show a loader only if the chunk takes a moment (avoids a flash).
  const loaderTimer = window.setTimeout(() => { if (token === navToken) main.replaceChildren(loadingState()) }, 150)
  let mod: ScreenModule
  try {
    mod = await route.load()
  } catch (err) {
    window.clearTimeout(loaderTimer)
    if (token !== navToken) return
    // Usually a new deploy replaced the chunk: a reload fetches the new one.
    main.replaceChildren(errorState(err, () => location.reload()))
    return
  }
  window.clearTimeout(loaderTimer)
  if (token !== navToken) return
  main.replaceChildren()
  main.classList.add('screen-enter')
  try {
    const result = await mod.render(main, params)
    if (token !== navToken) { if (typeof result === 'function') result(); return }
    cleanup = typeof result === 'function' ? result : null
  } catch (err) {
    if (token !== navToken) return
    console.error(err)
    main.replaceChildren(errorState(err, () => rerender()))
  }
  if (o.focus) main.focus({ preventScroll: true })
}
