// Buttons. Primary = big blue pill (the main action on a screen), sun = the
// one playful hero action (e.g. "Log pas"), secondary = outlined, ghost =
// text-only, onDark = outline on navy. All are ≥ 48 px tall.

import { h, icon, type Child } from '../dom'
import type { IconName } from './icons'

export type ButtonVariant = 'primary' | 'sun' | 'secondary' | 'ghost' | 'onDark'

export interface ButtonOptions {
  label: Child
  variant?: ButtonVariant
  size?: 'sm' | 'md' | 'lg'
  icon?: IconName
  iconAfter?: IconName
  block?: boolean
  /** Render as a link (internal paths are handled by the router). */
  href?: string
  type?: 'button' | 'submit'
  disabled?: boolean
  ariaLabel?: string
  onClick?: (ev: MouseEvent) => void
  class?: string
}

const VARIANT_CLASS: Record<ButtonVariant, string> = {
  primary: 'btn--primary', sun: 'btn--sun', secondary: 'btn--secondary', ghost: 'btn--ghost', onDark: 'btn--on-dark',
}

export function button(o: ButtonOptions): HTMLButtonElement | HTMLAnchorElement {
  const cls = ['btn', VARIANT_CLASS[o.variant ?? 'primary'], o.size && o.size !== 'md' ? `btn--${o.size}` : '', o.block ? 'btn--block' : '', o.class ?? '']
  const content = [o.icon ? icon(o.icon) : null, h('span', null, o.label), o.iconAfter ? icon(o.iconAfter) : null]
  if (o.href) {
    return h('a', { class: cls, href: o.href, 'aria-label': o.ariaLabel, 'aria-disabled': o.disabled ? 'true' : undefined, onClick: o.onClick }, content)
  }
  return h('button', { class: cls, type: o.type ?? 'button', disabled: o.disabled, 'aria-label': o.ariaLabel, onClick: o.onClick }, content)
}

/** Show a spinner on a button while a promise runs; returns the promise's result. */
export async function withLoading<T>(btn: HTMLElement, work: () => Promise<T>): Promise<T> {
  btn.classList.add('is-loading')
  btn.setAttribute('aria-busy', 'true')
  if (btn instanceof HTMLButtonElement) btn.disabled = true
  try {
    return await work()
  } finally {
    btn.classList.remove('is-loading')
    btn.removeAttribute('aria-busy')
    if (btn instanceof HTMLButtonElement) btn.disabled = false
  }
}

/** Round icon-only button (top bar, sheet close). Always needs an accessible label. */
export function iconButton(name: IconName, label: string, onClick?: (ev: MouseEvent) => void, cls = ''): HTMLButtonElement {
  return h('button', { class: ['icon-btn', cls], type: 'button', 'aria-label': label, title: label, onClick }, icon(name))
}
