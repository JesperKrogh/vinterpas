// Tiny DOM helpers. Every screen builds its UI with h(), which creates real
// nodes (text children become text nodes), so values from the API are never
// parsed as HTML. raw() is only for trusted constant markup (our own SVGs).

import { icons, type IconName } from './ui/icons'

export type Child = Node | string | number | false | null | undefined | Child[]

type Handler = (ev: any) => void
export interface Props {
  class?: string | (string | false | null | undefined)[]
  style?: string | Partial<CSSStyleDeclaration> | Record<string, string>
  dataset?: Record<string, string>
  [key: string]: unknown
}

const HTML_ESCAPES: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }

/** Escape a value for HTML text or a quoted attribute. null/undefined → ''. */
export function escape(value: unknown): string {
  if (value === null || value === undefined) return ''
  return String(value).replace(/[&<>"']/g, ch => HTML_ESCAPES[ch])
}

/** Append children (flattening arrays, skipping false/null/undefined). */
export function append(parent: Node, ...children: Child[]): void {
  for (const c of children) {
    if (c === null || c === undefined || c === false) continue
    if (Array.isArray(c)) append(parent, ...c)
    else if (c instanceof Node) parent.appendChild(c)
    else parent.appendChild(document.createTextNode(String(c)))
  }
}

/**
 * Hyperscript: h('button', { class: 'btn', onClick: fn, 'aria-label': x }, 'Text').
 * - `on<Event>` props become listeners, `class` accepts a list, `style` a string
 *   or object, `dataset` sets data-*; boolean true/false toggles an attribute.
 * - Tag `svg:<name>` creates an SVG element.
 */
export function h<K extends keyof HTMLElementTagNameMap>(tag: K, props?: Props | null, ...children: Child[]): HTMLElementTagNameMap[K]
export function h(tag: string, props?: Props | null, ...children: Child[]): HTMLElement
export function h(tag: string, props?: Props | null, ...children: Child[]): Element {
  const isSvg = tag.startsWith('svg:')
  const el = isSvg ? document.createElementNS('http://www.w3.org/2000/svg', tag.slice(4)) : document.createElement(tag)
  if (props) {
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue
      if (key === 'class') {
        const cls = Array.isArray(value) ? value.filter(Boolean).join(' ') : String(value)
        if (cls) el.setAttribute('class', cls)
      } else if (key === 'style') {
        if (typeof value === 'string') el.setAttribute('style', value)
        else for (const [k, v] of Object.entries(value as Record<string, string>)) {
          if (k.startsWith('--')) (el as HTMLElement).style.setProperty(k, v)
          else ((el as HTMLElement).style as any)[k] = v
        }
      } else if (key === 'dataset') {
        for (const [k, v] of Object.entries(value as Record<string, string>)) (el as HTMLElement).dataset[k] = v
      } else if (key.startsWith('on') && typeof value === 'function') {
        el.addEventListener(key.slice(2).toLowerCase(), value as Handler)
      } else if (key === 'value' && 'value' in el) {
        (el as HTMLInputElement).value = String(value)
      } else if (key === 'checked' && 'checked' in el) {
        (el as HTMLInputElement).checked = Boolean(value)
      } else {
        el.setAttribute(key, value === true ? '' : String(value))
      }
    }
  }
  append(el, ...children)
  return el
}

/** Parse trusted, constant markup (our own SVG strings) into a fragment. Never pass user data. */
export function raw(markup: string): DocumentFragment {
  const tpl = document.createElement('template')
  tpl.innerHTML = markup
  return tpl.content
}

/** An inline SVG icon as a node. */
export function icon(name: IconName): DocumentFragment {
  return raw(icons[name])
}

/** Remove all children and append new ones. */
export function mount(parent: Element, ...children: Child[]): void {
  parent.replaceChildren()
  append(parent, ...children)
}

/** True when the user asked the OS for less motion. */
export function reducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

let uid = 0
/** A unique id for aria-labelledby / for= pairs. */
export function uniqueId(prefix = 'vp'): string {
  uid += 1
  return `${prefix}-${uid}`
}
