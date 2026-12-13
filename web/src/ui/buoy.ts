// Buoys: the app's progress symbol ("fill the week's buoys").
// - buoy({ value, max }) — one buoy filled value/max (small indicator per sailor: 0/2, 1/2, 2/2)
// - buoyPair(sessions, goal) — Home's big row: one large buoy per pas in the goal
// The fill rises smoothly from 0 on first render and on setBuoyValue().

import { h, raw } from '../dom'
import { t } from '../i18n'

export type BuoySize = 'sm' | 'md' | 'lg'

export interface BuoyOptions {
  value: number
  max?: number
  size?: BuoySize
  /** Accessible label; defaults to "1 af 2 pas". Pass '' for decorative. */
  label?: string
  /** Show "1/2" under the buoy. */
  showCount?: boolean
  /** Delay (ms) before the fill animates — staggers a row of buoys. */
  delay?: number
  /** Animate from empty (default true). */
  animate?: boolean
}

let seq = 0

function buoySvg(id: string): string {
  // viewBox 60×80: topmark, can-shaped body, white band, waterline.
  return `<svg viewBox="0 0 60 80" aria-hidden="true" focusable="false">
  <defs><clipPath id="${id}"><path d="M15 27q0-8 8-8h14q8 0 8 8l4 31q0 7-7 7H18q-7 0-7-7z"/></clipPath></defs>
  <g class="buoy__float">
    <path d="M30 4v15" stroke="#0b1f3a" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M30 2.5l7.5 6h-15z" fill="#facc15" stroke="#0b1f3a" stroke-width="1.8" stroke-linejoin="round"/>
    <g class="buoy__body">
      <path d="M15 27q0-8 8-8h14q8 0 8 8l4 31q0 7-7 7H18q-7 0-7-7z" fill="#eef5fb"/>
      <g clip-path="url(#${id})">
        <rect class="buoy__fill" x="8" y="19" width="44" height="46" fill="#facc15"/>
        <path class="buoy__shine" d="M20 26q0-3 3-3h3l-2 34h-5z" fill="#fff" opacity="0"/>
        <path d="M8 38h44v8H8z" fill="#fff" opacity=".92"/>
      </g>
      <path d="M15 27q0-8 8-8h14q8 0 8 8l4 31q0 7-7 7H18q-7 0-7-7z" fill="none" stroke="#0b1f3a" stroke-width="3" stroke-linejoin="round"/>
    </g>
  </g>
  <path d="M2 68q7-4 14 0t14 0 14 0 14 0" fill="none" stroke="#5ea7dc" stroke-width="3" stroke-linecap="round"/>
  <path d="M8 75q5.5-3 11 0t11 0 11 0 11 0" fill="none" stroke="#95c6ea" stroke-width="2.4" stroke-linecap="round"/>
</svg>`
}

/** One buoy. Returns the element; update later with setBuoyValue(). */
export function buoy(o: BuoyOptions): HTMLElement {
  const max = Math.max(1, o.max ?? 2)
  const value = Math.max(0, Math.min(max, o.value))
  seq += 1
  const label = o.label ?? t('common.buoy.label', { done: value, goal: max })
  const el = h('span', {
    class: ['buoy', `buoy--${o.size ?? 'sm'}`],
    role: label ? 'img' : undefined,
    'aria-label': label || undefined,
    'aria-hidden': label ? undefined : 'true',
    style: { '--fill': o.animate === false ? String(value / max) : '0' },
    dataset: { value: String(value), max: String(max) },
  }, raw(buoySvg(`buoy-clip-${seq}`)))
  if (o.showCount) el.appendChild(h('span', { class: 'buoy__label', 'aria-hidden': 'true' }, `${value}/${max}`))
  if (o.delay) el.style.setProperty('--delay', `${o.delay}ms`)
  const fillEl = el.querySelector<SVGElement>('.buoy__fill')
  if (fillEl && o.delay) fillEl.style.transitionDelay = `${o.delay}ms`
  if (o.animate !== false) {
    requestAnimationFrame(() => requestAnimationFrame(() => setBuoyValue(el, value)))
  } else if (value >= max) {
    el.classList.add('is-full')
  }
  return el
}

/** Change a buoy's fill with the smooth rise animation (e.g. right after logging a pas). */
export function setBuoyValue(el: HTMLElement, value: number, label?: string): void {
  const max = Number(el.dataset.max || 2)
  const v = Math.max(0, Math.min(max, value))
  el.dataset.value = String(v)
  el.style.setProperty('--fill', String(v / max))
  el.classList.toggle('is-full', v >= max)
  if (el.getAttribute('role') === 'img') el.setAttribute('aria-label', label ?? t('common.buoy.label', { done: v, goal: max }))
  const count = el.querySelector('.buoy__label')
  if (count) count.textContent = `${v}/${max}`
}

/**
 * Home's big row: `goal` large buoys, the first `sessions` of them filled,
 * with the caption "1 af 2 pas". The whole row is one image for screen readers.
 */
export function buoyPair(sessions: number, goal = 2, o: { size?: BuoySize; caption?: boolean } = {}): HTMLElement {
  const label = t('common.buoy.label', { done: Math.min(sessions, goal), goal })
  const row = h('div', { class: 'buoy-pair', role: 'img', 'aria-label': label })
  for (let i = 0; i < goal; i++) {
    row.appendChild(buoy({ value: i < sessions ? 1 : 0, max: 1, size: o.size ?? 'lg', label: '', delay: 150 + i * 350 }))
  }
  if (o.caption === false) return row
  return h('div', { class: 'stack', style: '--stack-gap: var(--sp-2)' },
    row, h('p', { class: 'buoy-pair__caption', 'aria-hidden': 'true' }, label))
}
