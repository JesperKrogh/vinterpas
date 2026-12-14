// Side navigation for tablet and desktop (ADR-022). The phone keeps the bottom
// tab bar; from 600 px the same destinations move to the left:
// - tablet (600-1023 px): a navigation rail with icon + label, and "Mere"
//   that opens the menu as a dialog,
// - desktop (≥ 1024 px): a sidebar that also lists every menu item, so the
//   menu never has to be opened.
// Both are rendered by the shell; CSS decides which one shows (no resize JS).

import { h, icon, raw } from '../dom'
import { t } from '../i18n'
import { getMe } from '../state'
import { LOGO } from './art'
import { menuItems, openMenu } from './menu'
import { TABS, type TabKey } from './tabbar'

/** The item whose path the current URL is in, e.g. /admin/tur → /admin. */
function currentPath(): string {
  return location.pathname.replace(/\/+$/, '') || '/'
}

function isCurrent(path: string): boolean {
  const here = currentPath()
  return here === path || (path !== '/' && here.startsWith(`${path}/`))
}

export function sidenav(active: TabKey | null): HTMLElement {
  const me = getMe()
  const primary = TABS.map(tab =>
    h('a', { class: 'snav__item', href: tab.path, 'aria-current': tab.key === active ? 'page' : undefined },
      h('span', { class: 'snav__icon', 'aria-hidden': 'true' }, icon(tab.icon)),
      h('span', { class: 'snav__label' }, t(tab.label))))
  const more = h('button', {
    class: 'snav__item snav__more', type: 'button', 'aria-haspopup': 'dialog',
    'aria-current': active === 'more' ? 'page' : undefined, onClick: () => openMenu(),
  },
  h('span', { class: 'snav__icon', 'aria-hidden': 'true' }, icon('more')),
  h('span', { class: 'snav__label' }, t('common.nav.more')))

  const items = menuItems()
  const links = items.filter(i => i.path)
  const actions = items.filter(i => !i.path)
  const secondary = h('ul', { class: 'snav__list snav__list--more', 'aria-label': t('common.nav.more') }, links.map(item =>
    h('li', null, h('a', { class: 'snav__item', href: item.path, 'aria-current': active === 'more' && isCurrent(item.path!) ? 'page' : undefined },
      h('span', { class: 'snav__icon', 'aria-hidden': 'true' }, icon(item.icon)),
      h('span', { class: 'snav__label' }, t(item.label))))))
  const foot = h('div', { class: 'snav__foot' },
    me.principal.first_name ? h('p', { class: 'snav__who' }, t('common.menu.signed_in_as', { name: me.principal.first_name })) : null,
    actions.map(item => h('button', { class: 'snav__item', type: 'button', onClick: item.onClick },
      h('span', { class: 'snav__icon', 'aria-hidden': 'true' }, icon(item.icon)),
      h('span', { class: 'snav__label' }, t(item.label)))))

  return h('nav', { class: 'snav on-dark', 'aria-label': t('common.nav.label') },
    h('a', { class: 'snav__brand', href: '/', 'aria-label': t('common.nav.home') },
      h('span', { class: 'snav__logo', 'aria-hidden': 'true' }, raw(LOGO)),
      h('span', { class: 'snav__name' }, t('common.app_name'))),
    h('ul', { class: 'snav__list' }, primary.map(a => h('li', null, a)), h('li', { class: 'snav__more-li' }, more)),
    h('p', { class: 'snav__heading', 'aria-hidden': 'true' }, t('common.nav.more')),
    secondary,
    foot)
}
