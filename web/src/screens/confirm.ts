// A small confirmation sheet ("Er du sikker?") with calm wording, used for removing and leaving.

import { ApiError } from '../api'
import { h } from '../dom'
import { t, tOr } from '../i18n'
import { button, withLoading } from '../ui/button'
import { notice } from '../ui/card'
import { openSheet } from '../ui/sheet'

export interface ConfirmOptions {
  title: string
  text: string
  confirmLabel: string
  /** Extra content between the text and the buttons (e.g. a typed-name field). */
  extra?: HTMLElement
  /** Return false (or throw) to keep the sheet open. */
  onConfirm: () => Promise<boolean | void>
}

export function confirmSheet(o: ConfirmOptions): void {
  const error = h('div', { hidden: true, role: 'alert' })
  const yes = button({ label: o.confirmLabel, variant: 'primary', block: true, onClick: async () => {
    error.hidden = true
    try {
      const ok = await withLoading(yes, o.onConfirm)
      if (ok !== false) sheet.close()
    } catch (err) {
      const key = err instanceof ApiError ? err.messageKey : 'common.error.generic'
      error.replaceChildren(notice(tOr(key, t('common.error.generic')), { icon: 'info' }))
      error.hidden = false
    }
  } })
  const sheet = openSheet({
    title: o.title,
    content: h('div', { class: 'stack' }, h('p', null, o.text), o.extra ?? null, error,
      yes, button({ label: t('common.action.cancel'), variant: 'ghost', block: true, onClick: () => sheet.close() })),
  })
}
