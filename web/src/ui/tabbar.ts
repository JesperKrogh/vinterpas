// Bottom tab bar (mobile first): Hjem · Søkort · Øvelser · Mærker · Mere.
// "Mere" opens the menu sheet. Respects the home-indicator safe area.
// Phone only: from 600 px the shell shows ui/sidenav.ts instead (ADR-022).

import { h, icon } from '../dom'
import { t } from '../i18n'
import type { IconName } from './icons'
import { openMenu } from './menu'
import { isAdminMode } from '../adminMode'
import { getMe, isLocalOrTest } from '../state'

export type TabKey = 'home' | 'chart' | 'exercises' | 'badges' | 'more'

/** Admin mode (ADR-023) has its own primary destinations; the active one comes from the URL. */
export const ADMIN_TABS: { path: string; icon: IconName; label: string }[] = [
  { path: '/admin/pilot', icon: 'users', label: 'common.nav.admin_pilot' },
  { path: '/admin/tur', icon: 'map', label: 'common.nav.admin_tour' },
  { path: '/admin/invitationer', icon: 'messageCircle', label: 'common.nav.admin_invites' },
  { path: '/admin/tid', icon: 'clock', label: 'common.nav.admin_time' },
]

/** The admin tabs for this environment (time and jobs only exist in local/test). */
export function adminTabs(): typeof ADMIN_TABS {
  return ADMIN_TABS.filter(a => a.path !== '/admin/tid' || isLocalOrTest(getMe()))
}

export function onPath(path: string): boolean {
  const here = location.pathname.replace(/\/+$/, '') || '/'
  return here === path || here.startsWith(`${path}/`)
}

export const TABS: { key: TabKey; path: string; icon: IconName; label: string }[] = [
  { key: 'home', path: '/', icon: 'home', label: 'common.nav.home' },
  { key: 'chart', path: '/sokort', icon: 'map', label: 'common.nav.chart' },
  { key: 'exercises', path: '/traen', icon: 'dumbbell', label: 'common.nav.exercises' },
  { key: 'badges', path: '/maerker', icon: 'award', label: 'common.nav.badges' },
]

export function tabbar(active: TabKey | null): HTMLElement {
  const admin = isAdminMode()
  if (admin) active = onPath('/dev') ? 'more' : null
  const items = (admin ? adminTabs().map(a => ({ ...a, key: a.path })) : TABS).map(tab =>
    h('a', { class: 'tab', href: tab.path, 'aria-current': admin ? (onPath(tab.path) ? 'page' : undefined) : (tab.key === active ? 'page' : undefined) },
      h('span', { class: 'tab__icon', 'aria-hidden': 'true' }, icon(tab.icon)),
      h('span', null, t(tab.label))))
  const more = h('button', { class: 'tab', type: 'button', 'aria-haspopup': 'dialog', 'aria-current': active === 'more' ? 'page' : undefined, onClick: () => openMenu() },
    h('span', { class: 'tab__icon', 'aria-hidden': 'true' }, icon('more')),
    h('span', null, t('common.nav.more')))
  return h('nav', { class: 'tabbar', 'aria-label': t('common.nav.label') }, items, more)
}
