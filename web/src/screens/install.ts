// Install guide (spec 4.2): on iOS outside the installed app, three drawn steps and "Det har jeg gjort";
// on Android the browser's own install prompt when it offers one. Push reminders are offered after install,
// from a click (offline/pwa.ts).

import './family.css'
import { h, raw } from '../dom'
import { t } from '../i18n'
import { canPromptInstall, enablePush, isIos, isStandalone, onInstallPromptChange, promptInstall, pushState } from '../offline/pwa'
import { navigate } from '../router'
import { button } from '../ui/button'
import { notice } from '../ui/card'
import { toast } from '../ui/toast'
import { getMe } from '../state'

const SHARE = `<svg viewBox="0 0 64 64" aria-hidden="true"><rect x="6" y="44" width="52" height="14" rx="7" fill="#c4e0f4"/><g fill="none" stroke="#1a56db" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"><path d="M32 36V8M22 17l10-10 10 10"/><path d="M20 26h-4a3 3 0 0 0-3 3v13a3 3 0 0 0 3 3h32a3 3 0 0 0 3-3V29a3 3 0 0 0-3-3h-4"/></g></svg>`
const ADD = `<svg viewBox="0 0 64 64" aria-hidden="true"><rect x="8" y="8" width="48" height="48" rx="12" fill="#fff" stroke="#1a56db" stroke-width="4"/><path d="M32 20v24M20 32h24" stroke="#1a56db" stroke-width="5" stroke-linecap="round"/></svg>`
const ICON = `<svg viewBox="0 0 64 64" aria-hidden="true"><rect x="8" y="8" width="48" height="48" rx="13" fill="#0b1f3a"/><path d="M32 16v26" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><path d="M33.5 18 46 40H33.5z" fill="#facc15"/><path d="M30.5 22 21 40h9.5z" fill="#fff"/><path d="M16 44h32l-4 6H20z" fill="#1a56db"/></svg>`

export function render(root: HTMLElement): () => void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)
  const loggedIn = getMe().principal.kind !== 'anon'

  async function paint(): Promise<void> {
    const standalone = isStandalone()
    const nodes: (HTMLElement | null)[] = [h('h1', { class: 'page__title' }, t('install.title'))]
    if (standalone) {
      nodes.push(notice(t('install.installed'), { icon: 'check', tone: 'kelp' }))
      nodes.push(...(await pushBlock()))
    } else if (isIos()) {
      nodes.push(h('p', { class: 'page__lead' }, t('install.ios.lead')))
      nodes.push(h('ol', { class: 'guide' }, [[SHARE, 'share'], [ADD, 'add'], [ICON, 'open']].map(([svg, k], i) => h('li', { class: 'card guide__step' },
        h('div', { class: 'guide__art' }, raw(svg)),
        h('div', null, h('span', { class: 'guide__n' }, t('install.step', { n: i + 1 })), h('p', null, t(`install.ios.${k}`)))))))
      nodes.push(notice(t('install.ios.why'), { icon: 'info' }))
      nodes.push(button({ label: t('install.done'), size: 'lg', block: true, icon: 'check', onClick: () => { localStorage.setItem('vp_ios_guide_done', '1'); navigate('/') } }))
    } else if (canPromptInstall()) {
      nodes.push(h('p', { class: 'page__lead' }, t('install.android.lead')))
      nodes.push(button({ label: t('install.android.button'), size: 'lg', block: true, icon: 'download', onClick: async () => { if (await promptInstall()) toast(t('install.android.ok'), { tone: 'success' }) } }))
      nodes.push(...(await pushBlock()))
    } else {
      nodes.push(h('p', { class: 'page__lead' }, t('install.other.lead')))
      nodes.push(...(await pushBlock()))
    }
    view.replaceChildren(...nodes.filter((n): n is HTMLElement => n !== null))
  }

  /** The reminder button: only for logged-in people, and it asks for permission only when pressed. */
  async function pushBlock(): Promise<HTMLElement[]> {
    if (!loggedIn) return []
    const state = await pushState()
    if (state === 'on') return [notice(t('install.push.on'), { icon: 'check', tone: 'kelp' })]
    if (state === 'denied') return [notice(t('install.push.denied'), { icon: 'info' })]
    if (state !== 'off') return []
    const btn = button({ label: t('install.push.button'), size: 'lg', block: true, variant: 'secondary', icon: 'sparkles', onClick: async () => {
      try {
        const next = await enablePush()
        toast(t(next === 'on' ? 'install.push.enabled' : 'install.push.not_enabled'), { tone: next === 'on' ? 'success' : 'info' })
      } catch { toast(t('common.error.generic')) }
      void paint()
    } })
    return [h('p', { class: 'muted' }, t('install.push.lead')), btn]
  }

  void paint()
  return onInstallPromptChange(() => void paint())
}
