// Empty, loading and error states. Friendly and calm: an illustration, one
// short line and (optionally) one action. Errors never blame the user.

import { h, raw, type Child } from '../dom'
import { t, tOr } from '../i18n'
import { ApiError } from '../api'
import { ART_ANCHORED, ART_BUOY, ART_CALM } from './art'
import { button } from './button'

export interface StateOptions {
  title: Child
  text?: Child
  art?: 'calm' | 'anchored' | 'none'
  action?: HTMLElement
}

export function emptyState(o: StateOptions): HTMLElement {
  const art = o.art === 'none' ? null : raw(o.art === 'anchored' ? ART_ANCHORED : ART_CALM)
  const artEl = art ? h('div', { class: 'state__art' }, art) : null
  return h('div', { class: 'state' },
    artEl,
    h('h2', { class: 'state__title' }, o.title),
    o.text ? h('p', { class: 'state__text' }, o.text) : null,
    o.action ?? null)
}

/** A bobbing buoy with "Henter …" for screen readers and sighted users. */
export function loadingState(text = t('common.state.loading')): HTMLElement {
  return h('div', { class: 'state state--loading', role: 'status', 'aria-live': 'polite' },
    h('div', { class: 'state__art' }, raw(ART_BUOY)),
    h('p', { class: 'state__text' }, text))
}

/** Grey placeholder blocks while content loads (height in px). */
export function skeleton(heights: number[]): HTMLElement {
  return h('div', { class: 'stack', 'aria-hidden': 'true' }, heights.map(px => h('div', { class: 'skeleton', style: `height:${px}px` })))
}

/** Turn any thrown error into a friendly state with "Prøv igen". */
export function errorState(err: unknown, retry?: () => void): HTMLElement {
  const offline = err instanceof ApiError && err.isNetwork
  const key = err instanceof ApiError ? err.messageKey : 'common.error.generic'
  return emptyState({
    art: 'anchored',
    title: offline ? t('common.error.offline_title') : t('common.error.title'),
    text: tOr(key, t('common.error.generic')),
    action: retry ? button({ label: t('common.action.retry'), variant: 'secondary', icon: 'refresh', onClick: retry }) : undefined,
  })
}
