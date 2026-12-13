// DA | EN switch. Takes effect at once (the router re-renders on change)
// and is saved via POST /api/locale. Used in the top bar and in settings.

import { h } from '../dom'
import { getLocale, LOCALES, onLocaleChange, setLocale, t, type Locale } from '../i18n'

export function langSwitch(variant: 'dark' | 'light' = 'dark'): HTMLElement {
  const group = h('div', { class: ['lang', variant === 'light' ? 'lang--light' : ''], role: 'group', 'aria-label': t('common.language.label') })
  const buttons = LOCALES.map((loc: Locale) => {
    const b = h('button', {
      class: 'lang__opt', type: 'button', lang: loc,
      'aria-pressed': String(loc === getLocale()),
      'aria-label': t(`common.language.${loc}`),
      onClick: () => { if (loc !== getLocale()) setLocale(loc) },
    }, loc.toUpperCase())
    group.appendChild(b)
    return b
  })
  // Keep the pressed state right even if the parent isn't re-rendered.
  const off = onLocaleChange(l => {
    if (!group.isConnected) { off(); return }
    buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(LOCALES[i] === l)))
  })
  return group
}
