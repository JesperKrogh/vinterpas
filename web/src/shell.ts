// The app frame around every screen: env bar (local/test), top bar, the
// <main> the router renders into, and the navigation: a bottom tab bar on a
// phone, a rail (tablet) or sidebar (desktop) from 600 px (ADR-022). Both
// navs are in the DOM; CSS shows the one that fits the width.

import { formatDate, formatTime, t } from './i18n'
import { now } from './clock'
import { getMe, isLocalOrTest } from './state'
import { topbar } from './ui/topbar'
import { tabbar, type TabKey } from './ui/tabbar'
import { sidenav } from './ui/sidenav'
import { h, icon } from './dom'
import { isAdminMode } from './adminMode'
import { leaveAdminMode } from './ui/menu'

export interface ChromeOptions {
  /** 'app' = top bar (+ tab bar when logged in), 'bare' = full-bleed screen (landing, onboarding) */
  chrome: 'app' | 'bare'
  tab: TabKey | null
  title: string
  subtitle?: string
  back?: string
  /** Content width on tablet/desktop: 'read' (~720 px, default) or 'wide' (dashboards, ~1200 px). */
  width?: 'read' | 'wide'
}

let main: HTMLElement | null = null

/** Build the frame into #app and return the <main> element screens render into. */
export function renderShell(root: HTMLElement, o: ChromeOptions): HTMLElement {
  const me = getMe()
  const loggedIn = me.principal.kind !== 'anon'
  const showTabs = o.chrome === 'app' && loggedIn
  main = h('main', { class: 'app__main', id: 'main', tabindex: '-1' })
  const admin = o.chrome === 'app' && loggedIn && isAdminMode()
  const frame = h('div', { class: ['app', showTabs ? 'app--tabs app--nav' : '', admin ? 'app--admin' : '', o.chrome === 'bare' ? 'app--bare' : '', o.width === 'wide' ? 'app--wide' : ''] },
    h('a', { class: 'skip-link', href: '#main' }, t('common.action.skip_to_content')),
    envBar(),
    admin ? adminBar() : null,
    showTabs ? sidenav(o.tab) : null,
    o.chrome === 'app' ? topbar({ title: o.title, subtitle: o.subtitle, back: o.back, menu: loggedIn }) : null,
    main,
    showTabs ? tabbar(o.tab) : null)
  root.replaceChildren(frame)
  root.removeAttribute('aria-busy')
  return main
}

/** The env strip shown in local/test: "LOCAL · fre. 18. dec. 17:00 (falsk tid)". Links to /dev/login. */
export function envBar(): HTMLElement | null {
  const me = getMe()
  if (!isLocalOrTest(me)) return null
  const when = `${formatDate(now().toISOString(), 'weekday')} ${formatTime(now().toISOString())}`
  return h('a', { class: 'envbar', href: '/dev/login', 'aria-label': t('dev.env.aria', { env: me.env.app_env }) },
    h('span', { class: 'envbar__env' }, String(me.env.app_env).toUpperCase()),
    h('span', null, me.env.fake_now ? t('dev.env.fake_time', { time: when }) : t('dev.env.real_time_at', { time: when })))
}

/** The ADMIN strip that makes admin mode unmistakable, with the way back to the app. */
function adminBar(): HTMLElement {
  return h('div', { class: 'adminbar', role: 'region', 'aria-label': t('admin.mode.label'), 'data-testid': 'admin-bar' },
    h('span', { class: 'adminbar__badge' }, h('span', { class: 'adminbar__icon', 'aria-hidden': 'true' }, icon('shield')), t('admin.mode.badge')),
    h('span', { class: 'adminbar__text' }, t('admin.mode.text')),
    h('button', { type: 'button', class: 'adminbar__back', 'data-testid': 'leave-admin', onClick: () => leaveAdminMode() }, t('common.nav.back_to_app')))
}
