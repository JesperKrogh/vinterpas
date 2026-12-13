// Placeholder for screens that another agent builds. Owners replace the
// screen file entirely; this helper can then be deleted when unused.

import { h } from '../dom'
import { t } from '../i18n'
import type { Params } from '../router'
import { emptyState } from '../ui/states'
import { button } from '../ui/button'

export function placeholder(root: HTMLElement, titleKey: string, params: Params = {}): void {
  const detail = Object.entries(params).map(([k, v]) => `${k}: ${v}`).join(' · ')
  root.append(emptyState({
    title: t(titleKey),
    text: h('span', null, t('common.stub.text'), detail ? h('span', { class: 'caption', style: 'display:block;margin-top:8px' }, detail) : null),
    action: button({ label: t('common.action.go_home'), href: '/', variant: 'secondary', icon: 'home' }),
  }))
}
