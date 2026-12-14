// Bottom tab bar (mobile first): Hjem · Søkort · Øvelser · Mærker · Mere.
// "Mere" opens the menu sheet. Respects the home-indicator safe area.
// Phone only: from 600 px the shell shows ui/sidenav.ts instead (ADR-022).

import { h, icon } from '../dom'
import { t } from '../i18n'
import type { IconName } from './icons'
import { openMenu } from './menu'

export type TabKey = 'home' | 'chart' | 'exercises' | 'badges' | 'more'

export const TABS: { key: TabKey; path: string; icon: IconName; label: string }[] = [
  { key: 'home', path: '/', icon: 'home', label: 'common.nav.home' },
  { key: 'chart', path: '/sokort', icon: 'map', label: 'common.nav.chart' },
  { key: 'exercises', path: '/traen', icon: 'dumbbell', label: 'common.nav.exercises' },
  { key: 'badges', path: '/maerker', icon: 'award', label: 'common.nav.badges' },
]

export function tabbar(active: TabKey | null): HTMLElement {
  const items = TABS.map(tab =>
    h('a', { class: 'tab', href: tab.path, 'aria-current': tab.key === active ? 'page' : undefined },
      h('span', { class: 'tab__icon', 'aria-hidden': 'true' }, icon(tab.icon)),
      h('span', null, t(tab.label))))
  const more = h('button', { class: 'tab', type: 'button', 'aria-haspopup': 'dialog', 'aria-current': active === 'more' ? 'page' : undefined, onClick: () => openMenu() },
    h('span', { class: 'tab__icon', 'aria-hidden': 'true' }, icon('more')),
    h('span', null, t('common.nav.more')))
  return h('nav', { class: 'tabbar', 'aria-label': t('common.nav.label') }, items, more)
}
