// "Bygger på": two option cards (pas A / pas B), each with title, a one-line focus and the six
// exercise names as small chips. Shared by the train intro and the log sheet.

import './baseChooser.css'
import { h } from '../dom'
import { t } from '../i18n'
import { tx, type PasContent } from '../screens/pasContent'

export type Base = 'A' | 'B'

export interface BaseChooser {
  el: HTMLElement
  /** Update the selected state (call after the base changed). */
  sync(base: Base): void
}

export function baseChooser(o: { content: PasContent | null | undefined; base: Base; labelledBy: string; onPick: (b: Base) => void }): BaseChooser {
  const cards = new Map<Base, HTMLButtonElement>()
  const el = h('div', { class: 'base-chooser', role: 'radiogroup', 'aria-labelledby': o.labelledBy },
    (['A', 'B'] as const).map(b => {
      const pas = o.content?.pas[b]
      const btn = h('button', {
        type: 'button', class: 'base-card', role: 'radio', 'aria-checked': String(b === o.base), dataset: { base: b },
        onClick: () => o.onPick(b),
      },
        h('span', { class: 'base-card__title' }, `${t('exercises.type.' + b.toLowerCase())}${pas ? ` · ${tx(pas.title)}` : ''}`),
        pas?.focus ? h('span', { class: 'base-card__focus' }, tx(pas.focus)) : null,
        pas ? h('span', { class: 'base-card__chips', 'aria-hidden': 'true' }, pas.exercises.map(e => h('span', { class: 'chip' }, tx(e.name)))) : null)
      cards.set(b, btn)
      return btn
    }))
  return { el, sync: base => { for (const [b, btn] of cards) btn.setAttribute('aria-checked', String(b === base)) } }
}
