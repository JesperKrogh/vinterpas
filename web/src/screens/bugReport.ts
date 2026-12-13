// "Noget virker ikke" (spec 1b): free text (max 500) plus automatic technical
// context. No screenshots. The context is shown before sending.

import './more.css'
import { ApiError, isPwa, post } from '../api'
import { h } from '../dom'
import { getLocale, t, tOr } from '../i18n'
import { getMe } from '../state'
import { button, withLoading } from '../ui/button'
import { notice } from '../ui/card'
import { lastScreen } from './lastScreen'

const MAX = 500

export function browserName(ua = navigator.userAgent): string {
  const m = /(Edg|OPR|Firefox|FxiOS|CriOS|Chrome|Version)\/([\d.]+)/.exec(ua)
  if (!m) return 'unknown'
  const name = m[1] === 'Edg' ? 'Edge' : m[1] === 'OPR' ? 'Opera' : m[1] === 'FxiOS' ? 'Firefox' : m[1] === 'CriOS' ? 'Chrome' : m[1] === 'Version' ? (/Safari/.test(ua) ? 'Safari' : 'WebView') : m[1]
  return `${name} ${m[2].split('.')[0]}`
}

export function osName(ua = navigator.userAgent): string {
  if (/Android/.test(ua)) return 'Android ' + (/Android ([\d.]+)/.exec(ua)?.[1] ?? '')
  if (/iPhone|iPad|iPod/.test(ua)) return 'iOS ' + (/OS ([\d_]+)/.exec(ua)?.[1] ?? '').replace(/_/g, '.')
  if (/Windows/.test(ua)) return 'Windows'
  if (/Mac OS X/.test(ua)) return 'macOS'
  if (/Linux/.test(ua)) return 'Linux'
  return 'unknown'
}

/** What the API keeps: app_version, browser, os, standalone, last_screen, locale, online. */
export function techContext(): Record<string, unknown> {
  return {
    app_version: getMe().version || 'unknown', browser: browserName(), os: osName().trim(), standalone: isPwa(),
    last_screen: lastScreen(), locale: getLocale(), online: navigator.onLine,
  }
}

export function render(root: HTMLElement): void {
  const ctx = techContext()
  const ta = h('textarea', { class: 'textarea', id: 'bug-text', maxlength: String(MAX), rows: '6' }) as HTMLTextAreaElement
  const count = h('span', { class: 'field__hint' }, t('feedback.counter', { n: 0, max: MAX }))
  const err = h('p', { class: 'field__hint fb-error', role: 'alert' })
  const view = h('div', { class: 'page stack stack--lg' })
  const sendBtn = button({ label: t('feedback.send'), block: true, size: 'lg', disabled: true, onClick: async () => {
    err.textContent = ''
    try {
      await withLoading(sendBtn, () => post('/api/feedback', { kind: 'bug', free_text: ta.value.trim(), tech_context: ctx }))
      view.replaceChildren(
        notice(h('span', null, h('strong', null, t('feedback.thanks.title')), ' ', t('feedback.bug.thanks')), { icon: 'heart', tone: 'kelp' }),
        button({ label: t('common.action.go_home'), href: '/', variant: 'secondary', icon: 'home' }))
    } catch (e) {
      err.textContent = tOr(e instanceof ApiError ? e.messageKey : 'common.error.generic', t('common.error.generic'))
    }
  } }) as HTMLButtonElement
  ta.addEventListener('input', () => {
    count.textContent = t('feedback.counter', { n: ta.value.length, max: MAX })
    sendBtn.disabled = ta.value.trim().length === 0
  })
  const rows: [string, string][] = [
    [t('feedback.bug.ctx.app'), String(ctx.app_version)], [t('feedback.bug.ctx.browser'), String(ctx.browser)],
    [t('feedback.bug.ctx.os'), String(ctx.os)], [t('feedback.bug.ctx.standalone'), t(ctx.standalone ? 'common.action.yes' : 'common.action.no')],
    [t('feedback.bug.ctx.screen'), String(ctx.last_screen)],
  ]
  view.append(
    h('h1', { class: 'page__title' }, t('feedback.bug.title')),
    h('p', { class: 'lead' }, t('feedback.bug.lead')),
    h('div', { class: 'field' }, h('label', { class: 'field__label', for: 'bug-text' }, t('feedback.bug.label')), h('span', { class: 'field__hint' }, t('feedback.weekly.hint')), ta, count),
    h('details', { class: 'fb-ctx' }, h('summary', null, t('feedback.bug.ctx.title')),
      h('p', { class: 'caption' }, t('feedback.bug.ctx.note')),
      h('dl', { class: 'fb-ctx__list' }, rows.map(([k, v]) => [h('dt', null, k), h('dd', null, v)]).flat())),
    err, sendBtn)
  root.append(view)
}
