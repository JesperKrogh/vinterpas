// Bottom sheet: an accessible modal dialog that slides up from the bottom
// (used for "Log pas", the Mere menu, confirmations). From 600 px wide it is
// a centred dialog instead (CSS, ADR-022) and cannot be swiped.
// - role="dialog" + aria-modal, labelled by its title
// - focus moves in, is trapped (Tab cycles), and returns to the opener
// - closes on Escape, backdrop tap, the close button, or a swipe down
// - the rest of the app is `inert` while open

import { h, type Child } from '../dom'
import { t } from '../i18n'
import { iconButton } from './button'

export interface SheetOptions {
  title: string
  /** Body content, or a builder that receives close(). */
  content: Child | ((close: () => void) => Child)
  /** Sticky footer (e.g. the big Gem button). */
  footer?: Child | ((close: () => void) => Child)
  /** Hide the visible title (still labels the dialog). */
  hideTitle?: boolean
  onClose?: () => void
  /** Element to receive initial focus (selector inside the sheet). */
  initialFocus?: string
}

export interface SheetHandle {
  close: () => void
  el: HTMLElement
}

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
const openSheets: SheetHandle[] = []

export function openSheet(o: SheetOptions): SheetHandle {
  const opener = document.activeElement as HTMLElement | null
  const titleId = `sheet-title-${Date.now().toString(36)}`
  let closed = false

  const backdrop = h('div', { class: 'sheet-backdrop', 'aria-hidden': 'true' })
  const body = h('div', { class: 'sheet__body' })
  const grip = h('div', { class: 'sheet__grip', 'aria-hidden': 'true' })
  const head = h('div', { class: 'sheet__head' },
    h('h2', { class: ['sheet__title', o.hideTitle ? 'sr-only' : ''], id: titleId }, o.title),
    iconButton('x', t('common.action.close'), () => close()))
  const sheet = h('div', { class: 'sheet', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': titleId, tabindex: '-1' }, grip, head, body)

  const close = () => {
    if (closed) return
    closed = true
    document.removeEventListener('keydown', onKey, true)
    sheet.classList.remove('is-open')
    backdrop.classList.remove('is-open')
    const idx = openSheets.indexOf(handle)
    if (idx >= 0) openSheets.splice(idx, 1)
    if (!openSheets.length) setBackgroundInert(false)
    window.setTimeout(() => { sheet.remove(); backdrop.remove() }, 400)
    if (opener && document.contains(opener)) opener.focus({ preventScroll: true })
    o.onClose?.()
  }
  const handle: SheetHandle = { close, el: sheet }

  const content = typeof o.content === 'function' ? o.content(close) : o.content
  if (content instanceof Node) body.appendChild(content)
  else body.append(h('div', null, content as Child))
  if (o.footer) {
    const foot = typeof o.footer === 'function' ? o.footer(close) : o.footer
    sheet.appendChild(h('div', { class: 'sheet__foot' }, foot))
  }

  const onKey = (ev: KeyboardEvent) => {
    if (openSheets[openSheets.length - 1] !== handle) return
    if (ev.key === 'Escape') { ev.preventDefault(); close(); return }
    if (ev.key !== 'Tab') return
    const items = Array.from(sheet.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(el => el.offsetParent !== null || el === document.activeElement)
    if (!items.length) { ev.preventDefault(); sheet.focus(); return }
    const first = items[0]
    const last = items[items.length - 1]
    if (ev.shiftKey && (document.activeElement === first || document.activeElement === sheet)) { ev.preventDefault(); last.focus() }
    else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus() }
  }

  backdrop.addEventListener('click', close)
  enableSwipe(sheet, [grip, head], close)

  document.body.append(backdrop, sheet)
  openSheets.push(handle)
  setBackgroundInert(true)
  document.addEventListener('keydown', onKey, true)
  requestAnimationFrame(() => requestAnimationFrame(() => {
    sheet.classList.add('is-open')
    backdrop.classList.add('is-open')
    const target = (o.initialFocus && sheet.querySelector<HTMLElement>(o.initialFocus)) || sheet
    target.focus({ preventScroll: true })
  }))
  return handle
}

/** Close every open sheet (e.g. on navigation). */
export function closeAllSheets(): void {
  for (const s of [...openSheets].reverse()) s.close()
}

function setBackgroundInert(on: boolean): void {
  const app = document.getElementById('app')
  if (!app) return
  if (on) app.setAttribute('inert', '')
  else app.removeAttribute('inert')
}

/** Drag the sheet down by its grip/header; release past 90 px (or a flick) to close. */
function enableSwipe(sheet: HTMLElement, handles: HTMLElement[], close: () => void): void {
  let startY = 0
  let startT = 0
  let dy = 0
  let active = false
  const onDown = (ev: PointerEvent) => {
    if ((ev.target as HTMLElement).closest('button')) return
    if (window.matchMedia('(min-width: 600px)').matches) return // a centred dialog: no swipe
    active = true
    startY = ev.clientY
    startT = performance.now()
    dy = 0
    sheet.classList.add('is-dragging')
    ;(ev.currentTarget as HTMLElement).setPointerCapture(ev.pointerId)
  }
  const onMove = (ev: PointerEvent) => {
    if (!active) return
    dy = Math.max(0, ev.clientY - startY)
    sheet.style.setProperty('--drag', `${dy}px`)
  }
  const onUp = () => {
    if (!active) return
    active = false
    sheet.classList.remove('is-dragging')
    const velocity = dy / Math.max(1, performance.now() - startT)
    if (dy > 90 || velocity > 0.6) close()
    sheet.style.setProperty('--drag', '0px')
  }
  for (const el of handles) {
    el.addEventListener('pointerdown', onDown)
    el.addEventListener('pointermove', onMove)
    el.addEventListener('pointerup', onUp)
    el.addEventListener('pointercancel', onUp)
  }
}
