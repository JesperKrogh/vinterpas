// Top bar: brand/title on the left, DA|EN and the menu on the right.
// Screens set their own title with setTitle(); the router sets a default
// from the route. A back button appears on sub-pages (e.g. one exercise).

import { h, raw } from '../dom'
import { t } from '../i18n'
import { LOGO } from './art'
import { iconButton } from './button'
import { langSwitch } from './langswitch'
import { openMenu } from './menu'

export interface TopbarOptions {
  title: string
  subtitle?: string
  /** Show a back arrow that goes to this path (or history.back() if '-1'). */
  back?: string
  /** Show the menu button (hidden for anonymous visitors). */
  menu?: boolean
  /** Transparent bar over a navy hero (landing). */
  clear?: boolean
}

export function topbar(o: TopbarOptions): HTMLElement {
  const back = o.back
    ? iconButton('chevronLeft', t('common.action.back'), () => {
        if (o.back === '-1' && history.length > 1) history.back()
        else window.dispatchEvent(new CustomEvent('vp:navigate', { detail: o.back === '-1' ? '/' : o.back }))
      }, 'topbar__back')
    : null
  const brand = h(o.back ? 'div' : 'a', { class: 'topbar__brand', href: o.back ? undefined : '/', 'aria-label': o.back ? undefined : t('common.nav.home') },
    o.back ? null : h('span', { class: 'topbar__logo' }, raw(LOGO)),
    h('span', { class: 'topbar__titles' },
      h('span', { class: 'topbar__title', 'data-topbar-title': '' }, o.title),
      h('span', { class: 'topbar__subtitle', 'data-topbar-subtitle': '', hidden: !o.subtitle }, o.subtitle ?? '')))
  return h('header', { class: ['topbar', 'on-dark', o.clear ? 'topbar--clear' : ''] },
    back, brand, langSwitch('dark'),
    o.menu ? iconButton('menu', t('common.nav.menu'), () => openMenu(), 'topbar__menu') : null)
}

/** Update the visible title (and optional subtitle) and the document title. */
export function setTitle(title: string, subtitle?: string): void {
  const el = document.querySelector('[data-topbar-title]')
  if (el) el.textContent = title
  const sub = document.querySelector<HTMLElement>('[data-topbar-subtitle]')
  if (sub) {
    sub.textContent = subtitle ?? ''
    sub.hidden = !subtitle
  }
  document.title = title === t('common.app_name') ? title : `${title} · ${t('common.app_name')}`
}
