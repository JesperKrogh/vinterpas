// Admin menu (admin only; the router and the API both check).

import './more.css'
import { h, icon } from '../dom'
import { t } from '../i18n'
import type { IconName } from '../ui/icons'

const ITEMS: { path: string; icon: IconName; key: string }[] = [
  { path: '/admin/pilot', icon: 'users', key: 'pilot' },
  { path: '/admin/tur', icon: 'map', key: 'tour' },
  { path: '/admin/invitationer', icon: 'messageCircle', key: 'invites' },
]

export function render(root: HTMLElement): void {
  root.append(h('div', { class: 'page stack stack--lg' },
    h('p', { class: 'lead' }, t('admin.menu.lead')),
    h('nav', { class: 'list', 'aria-label': t('common.nav.admin') }, ITEMS.map(i =>
      h('a', { class: 'list__item adm-menu', href: i.path },
        h('span', { class: 'list__icon', 'aria-hidden': 'true' }, icon(i.icon)),
        h('span', { class: 'list__label' }, t(`admin.menu.${i.key}.title`), h('span', { class: 'caption adm-menu__sub' }, t(`admin.menu.${i.key}.text`))),
        h('span', { class: 'list__chev', 'aria-hidden': 'true' }, icon('chevronRight')))))))
}
