// Landing (anonymous visitors): what Vinterpas is, "Log ind" for parents and
// youth 15+ (main-site login), and a big, obvious way in for children.

import './landing.css'
import { h, icon, raw } from '../dom'
import { t } from '../i18n'
import { loginUrl } from '../api'
import { getMe, isLocalOrTest } from '../state'
import { HERO_SCENE, LOGO } from '../ui/art'
import { button } from '../ui/button'
import { buoy } from '../ui/buoy'
import { langSwitch } from '../ui/langswitch'
import { setTitle } from '../ui/topbar'
import type { IconName } from '../ui/icons'

function step(n: number, iconName: IconName | null, title: string, text: string, art?: HTMLElement): HTMLElement {
  return h('li', { class: 'landing-step' },
    h('span', { class: 'landing-step__badge', 'aria-hidden': 'true' }, art ?? (iconName ? icon(iconName) : String(n))),
    h('div', { class: 'landing-step__body' },
      h('h3', null, title),
      h('p', null, text)))
}

export function render(root: HTMLElement): void {
  setTitle(t('common.app_name'))
  const me = getMe()
  let next = '/'
  try { next = sessionStorage.getItem('vp_next') || '/' } catch { /* ignore */ }

  const buoys = h('span', { class: 'landing-step__buoys' },
    buoy({ value: 1, max: 1, size: 'sm', label: '', delay: 600 }),
    buoy({ value: 0, max: 1, size: 'sm', label: '' }))

  root.append(
    h('div', { class: 'landing' },
      h('section', { class: 'landing__hero on-dark' },
        h('div', { class: 'landing__top' },
          h('span', { class: 'landing__brand' }, h('span', { class: 'landing__logo' }, raw(LOGO)), t('common.club_name')),
          langSwitch('dark')),
        h('div', { class: 'landing__intro' },
          h('p', { class: 'landing__eyebrow' }, t('landing.eyebrow')),
          h('h1', { class: 'landing__title' }, t('common.app_name')),
          h('p', { class: 'landing__lead' }, t('landing.lead'))),
        h('div', { class: 'landing__scene' }, raw(HERO_SCENE))),

      h('section', { class: 'landing__actions', 'aria-label': t('landing.actions_label') },
        button({ label: t('landing.login'), href: loginUrl(next), variant: 'primary', size: 'lg', block: true, icon: 'logIn', class: 'landing__login' }),
        h('p', { class: 'landing__hint' }, t('landing.login_hint')),
        h('a', { class: 'landing-kid', href: '/barn' },
          h('span', { class: 'landing-kid__art', 'aria-hidden': 'true' }, icon('smartphone')),
          h('span', { class: 'landing-kid__text' },
            h('strong', null, t('landing.kid_title')),
            h('span', null, t('landing.kid_text'))),
          h('span', { class: 'landing-kid__chev', 'aria-hidden': 'true' }, icon('arrowRight'))),
        isLocalOrTest(me) && me.env.auth_mode === 'dev'
          ? button({ label: t('landing.dev_login'), href: '/dev/login', variant: 'ghost', icon: 'key', block: true })
          : null),

      h('section', { class: 'landing__how', 'aria-labelledby': 'landing-how' },
        h('h2', { id: 'landing-how' }, t('landing.how_title')),
        h('ol', { class: 'landing-steps' },
          step(1, 'dumbbell', t('landing.step1_title'), t('landing.step1_text')),
          step(2, null, t('landing.step2_title'), t('landing.step2_text'), buoys),
          step(3, 'sailboat', t('landing.step3_title'), t('landing.step3_text')))),

      h('section', { class: 'landing__promise' },
        h('span', { class: 'landing__promise-icon', 'aria-hidden': 'true' }, icon('heart')),
        h('div', null,
          h('h2', null, t('landing.promise_title')),
          h('p', null, t('landing.promise_text')))),

      h('footer', { class: 'landing__foot' },
        h('a', { href: '/pas' }, t('landing.link_exercises')),
        h('span', { 'aria-hidden': 'true' }, '·'),
        h('a', { href: '/hjaelp' }, t('landing.link_help')),
        h('p', { class: 'caption' }, t('landing.footer')))))
}
