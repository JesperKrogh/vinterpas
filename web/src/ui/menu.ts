// The "Mere" menu (bottom sheet): everything that isn't a tab. Items depend
// on who is logged in — children never see settings, family, feedback
// free-text, admin or log out (spec 2.3/1b).

import { h, icon } from '../dom'
import { onLocaleChange, t } from '../i18n'
import { logout } from '../api'
import { getMe, isLocalOrTest } from '../state'
import type { IconName } from './icons'
import { langSwitch } from './langswitch'
import { openSheet } from './sheet'

interface Item { path?: string; icon: IconName; label: string; onClick?: () => void }

function isStandalone(): boolean {
  return window.matchMedia?.('(display-mode: standalone)').matches || (navigator as any).standalone === true
}

export function menuItems(): Item[] {
  const me = getMe()
  const p = me.principal
  const adultish = p.kind === 'guardian' || p.kind === 'youth'
  const items: Item[] = []
  if (p.kind === 'guardian' && me.family) items.push({ path: '/familie', icon: 'users', label: 'common.nav.family' })
  if (adultish) items.push({ path: '/indstillinger', icon: 'settings', label: 'common.nav.settings' })
  items.push({ path: '/hjaelp', icon: 'help', label: 'common.nav.help' })
  if (!isStandalone() && p.kind !== 'anon') items.push({ path: '/installer', icon: 'smartphone', label: 'common.nav.install' })
  if (adultish && me.tour?.features?.feedback) items.push({ path: '/feedback', icon: 'messageCircle', label: 'common.nav.feedback' })
  if (adultish) items.push({ path: '/fejl', icon: 'bug', label: 'common.nav.bug' })
  if (p.is_admin) items.push({ path: '/admin', icon: 'shield', label: 'common.nav.admin' })
  if (isLocalOrTest(me)) {
    items.push({ path: '/dev/login', icon: 'key', label: 'common.nav.dev_login' })
    items.push({ path: '/dev/ui', icon: 'palette', label: 'common.nav.dev_ui' })
  }
  if (p.kind !== 'anon' && p.kind !== 'child') items.push({ icon: 'logOut', label: 'common.action.logout', onClick: () => { void logout() } })
  return items
}

function menuContent(): HTMLElement {
  const me = getMe()
  return h('div', { class: 'stack' },
    me.principal.first_name ? h('p', { class: 'muted' }, t('common.menu.signed_in_as', { name: me.principal.first_name })) : null,
    h('div', { class: 'row row--between' },
      h('span', { class: 'field__label' }, t('common.language.label')),
      langSwitch('light')),
    h('nav', { class: 'list', 'aria-label': t('common.nav.more') },
      menuItems().map(item => {
        const inner = [
          h('span', { class: 'list__icon', 'aria-hidden': 'true' }, icon(item.icon)),
          h('span', { class: 'list__label' }, t(item.label)),
          item.path ? h('span', { class: 'list__chev', 'aria-hidden': 'true' }, icon('chevronRight')) : null,
        ]
        return item.path
          ? h('a', { class: 'list__item', href: item.path }, inner)
          : h('button', { class: 'list__item', type: 'button', onClick: item.onClick }, inner)
      })))
}

export function openMenu(): void {
  // Re-render in place when the language is switched from inside the menu.
  const off = onLocaleChange(() => {
    handle.el.querySelector('.sheet__title')!.textContent = t('common.nav.more')
    handle.el.querySelector('.sheet__body')!.replaceChildren(menuContent())
  })
  const handle = openSheet({ title: t('common.nav.more'), content: menuContent, onClose: off })
}
