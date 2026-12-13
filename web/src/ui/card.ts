// Cards: the one container for grouped content (rounded, soft shadow).
// statCard is the small "Streak: 5 uger" tile used in rows of two or three.

import { h, icon, type Child } from '../dom'
import type { IconName } from './icons'

export interface CardOptions {
  title?: Child
  eyebrow?: Child
  text?: Child
  icon?: IconName
  tone?: 'default' | 'flat' | 'sea' | 'sun' | 'navy'
  /** Makes the whole card a link with a chevron. */
  href?: string
  onClick?: () => void
  class?: string
  /** Heading level for the title (default h3). */
  level?: 2 | 3 | 4
}

export function card(o: CardOptions, ...children: Child[]): HTMLElement {
  const interactive = Boolean(o.href || o.onClick)
  const cls = ['card', o.tone && o.tone !== 'default' ? `card--${o.tone}` : '', interactive ? 'card--link' : '', o.class ?? '']
  const head = (o.title || o.eyebrow || o.icon)
    ? h('div', { class: 'card__head' },
        o.icon ? h('span', { class: 'card__icon', 'aria-hidden': 'true' }, icon(o.icon)) : null,
        h('div', { class: 'stack stack--sm', style: '--stack-gap:2px;min-width:0;flex:1' },
          o.eyebrow ? h('span', { class: 'card__eyebrow' }, o.eyebrow) : null,
          o.title ? h(`h${o.level ?? 3}`, { class: 'card__title' }, o.title) : null),
        interactive ? h('span', { class: 'card__chevron', 'aria-hidden': 'true' }, icon('chevronRight')) : null)
    : null
  const body = [head, o.text ? h('p', { class: 'card__text' }, o.text) : null, ...children]
  if (o.href) return h('a', { class: cls, href: o.href }, body)
  if (o.onClick) return h('button', { class: cls, type: 'button', onClick: o.onClick, style: 'text-align:left;width:100%' }, body)
  return h('section', { class: cls }, body)
}

export interface StatOptions {
  label: Child
  value: Child
  unit?: Child
  hint?: Child
  icon?: IconName
  tone?: 'default' | 'sun'
}

export function statCard(o: StatOptions): HTMLElement {
  return h('div', { class: ['stat', o.tone === 'sun' ? 'stat--sun' : ''] },
    h('span', { class: 'stat__label' }, o.icon ? icon(o.icon) : null, o.label),
    h('span', { class: 'stat__value' }, o.value, o.unit ? h('small', null, o.unit) : null),
    o.hint ? h('span', { class: 'stat__hint' }, o.hint) : null)
}

/** A friendly callout. Tone sea (info), sun (highlight) or kelp (done). Never alarming. */
export function notice(text: Child, o: { icon?: IconName; tone?: 'sea' | 'sun' | 'kelp' } = {}): HTMLElement {
  return h('div', { class: ['notice', o.tone && o.tone !== 'sea' ? `notice--${o.tone}` : ''], role: 'note' },
    icon(o.icon ?? 'info'), h('div', null, text))
}

/** Horizontal progress bar, value 0..1 (crew bar, route progress). */
export function progressBar(value: number, label: string, tone: 'blue' | 'sun' = 'blue'): HTMLElement {
  const v = Math.max(0, Math.min(1, value || 0))
  const fill = h('span', { class: 'bar__fill', style: { '--value': '0' } })
  const el = h('div', { class: ['bar', tone === 'sun' ? 'bar--sun' : ''], role: 'progressbar', 'aria-label': label, 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(Math.round(v * 100)) }, fill)
  requestAnimationFrame(() => requestAnimationFrame(() => fill.style.setProperty('--value', String(v))))
  return el
}
