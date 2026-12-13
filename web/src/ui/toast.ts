// Toasts: short, calm confirmations ("Gemt – sendes når du er online").
// One polite live region, so screen readers announce them without stealing focus.

import { h, icon } from '../dom'
import type { IconName } from './icons'

let region: HTMLElement | null = null

function ensureRegion(): HTMLElement {
  if (region && document.body.contains(region)) return region
  region = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite', 'aria-atomic': 'false' })
  document.body.appendChild(region)
  return region
}

export interface ToastOptions {
  tone?: 'info' | 'success' | 'offline'
  icon?: IconName
  /** ms before it fades (default 3200) */
  duration?: number
}

export function toast(message: string, o: ToastOptions = {}): void {
  const tone = o.tone ?? 'info'
  const ico: IconName = o.icon ?? (tone === 'success' ? 'check' : tone === 'offline' ? 'wifiOff' : 'info')
  const el = h('div', { class: ['toast', `toast--${tone}`] }, icon(ico), h('span', null, message))
  const r = ensureRegion()
  r.appendChild(el)
  while (r.children.length > 3) r.firstElementChild?.remove()
  window.setTimeout(() => {
    el.classList.add('is-leaving')
    el.addEventListener('animationend', () => el.remove(), { once: true })
    window.setTimeout(() => el.remove(), 600)
  }, o.duration ?? 3200)
}
