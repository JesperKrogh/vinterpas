// /dev/ui (local/test only): every shared component on one page, so
// reviewers can screenshot the design system and screen owners can copy
// the patterns. All sample text comes from locales/<lang>/dev.json.

import './dev.css'
import { h, icon } from '../dom'
import { formatNumber, t } from '../i18n'
import { ApiError } from '../api'
import { avatar, avatarName, avatarPicker, avatarToggle, AVATAR_KEYS } from '../ui/avatar'
import { buoy, buoyPair, setBuoyValue } from '../ui/buoy'
import { button, withLoading } from '../ui/button'
import { card, notice, progressBar, statCard } from '../ui/card'
import { celebrate } from '../ui/celebrate'
import { langSwitch } from '../ui/langswitch'
import { openSheet } from '../ui/sheet'
import { emptyState, errorState, loadingState, skeleton } from '../ui/states'
import { toast } from '../ui/toast'
import type { IconName } from '../ui/icons'

const SWATCHES = ['--navy', '--navy-2', '--blue', '--blue-dark', '--blue-soft', '--sun', '--sun-soft', '--sea-100', '--sea-300', '--sea-500', '--kelp', '--coral', '--text', '--text-muted', '--bg', '--surface']

function section(id: string, iconName: IconName, ...children: (Node | null)[]): HTMLElement {
  return h('section', { id: `ks-${id}`, class: 'stack', 'aria-labelledby': `ks-${id}-h` },
    h('h2', { class: 'ks__h', id: `ks-${id}-h` }, icon(iconName), t(`dev.ui.section.${id}`)),
    ...children)
}

function pressToggle(group: HTMLElement): void {
  group.addEventListener('click', ev => {
    const btn = (ev.target as Element).closest('button')
    if (!btn || !group.contains(btn)) return
    group.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === btn)))
  })
}

export function render(root: HTMLElement): void {
  const ids = ['colors', 'type', 'buttons', 'cards', 'buoys', 'avatars', 'forms', 'status', 'overlays', 'states', 'badges']

  // Buoy playground: tap "+1 pas" to fill the week, the second fill celebrates.
  let sessions = 1
  const pairHost = h('div', null, buoyPair(sessions, 2))
  const small = [0, 1, 2].map(n => buoy({ value: n, max: 2, size: 'sm', showCount: true, delay: n * 200 }))
  const md = buoy({ value: 1, max: 2, size: 'md', showCount: true })
  const addPas = button({
    label: t('dev.ui.add_pas'), icon: 'plus', variant: 'secondary', size: 'sm',
    onClick: () => {
      sessions = sessions >= 2 ? 0 : sessions + 1
      pairHost.replaceChildren(buoyPair(sessions, 2))
      setBuoyValue(md, sessions)
      if (sessions === 1) void celebrate({ title: t('dev.ui.celebrate_small_title'), text: t('dev.ui.celebrate_small_text') })
      if (sessions === 2) void celebrate({ title: t('dev.ui.celebrate_big_title'), text: t('dev.ui.celebrate_big_text'), big: true })
    },
  })

  const segmented = h('div', { class: 'segmented', role: 'group', 'aria-label': t('dev.ui.segmented_label') },
    h('button', { type: 'button', 'aria-pressed': 'true' }, t('dev.ui.seg_week')),
    h('button', { type: 'button', 'aria-pressed': 'false' }, t('dev.ui.seg_tour')))
  pressToggle(segmented)

  const choices = h('div', { class: 'grid-2', role: 'group', 'aria-label': t('dev.ui.choice_label') },
    h('button', { class: 'choice', type: 'button', 'aria-pressed': 'false' }, h('span', { class: 'choice__title' }, t('dev.ui.pas_a')), h('span', { class: 'choice__sub' }, t('dev.ui.pas_a_sub'))),
    h('button', { class: 'choice', type: 'button', 'aria-pressed': 'true' }, h('span', { class: 'choice__title' }, t('dev.ui.pas_b')), h('span', { class: 'choice__sub' }, t('dev.ui.pas_b_sub'))),
    h('button', { class: 'choice choice--quiet', type: 'button', 'aria-pressed': 'false', style: 'grid-column: 1 / -1' }, h('span', { class: 'choice__title' }, t('dev.ui.pas_long')), h('span', { class: 'choice__sub' }, t('dev.ui.pas_long_sub'))))
  pressToggle(choices)

  const sw = h('button', { class: 'switch', type: 'button', role: 'switch', 'aria-checked': 'true', 'aria-labelledby': 'ks-switch-l' })
  sw.addEventListener('click', () => sw.setAttribute('aria-checked', String(sw.getAttribute('aria-checked') !== 'true')))

  const loadingBtn = button({ label: t('dev.ui.btn_save'), icon: 'check' })
  loadingBtn.addEventListener('click', () => void withLoading(loadingBtn, () => new Promise(r => setTimeout(r, 1400))))

  root.append(h('div', { class: 'stack stack--lg dev ks' },
    h('header', { class: 'stack stack--sm' },
      h('p', { class: 'eyebrow' }, t('dev.eyebrow')),
      h('h1', null, t('dev.ui.title')),
      h('p', { class: 'muted' }, t('dev.ui.intro')),
      h('nav', { class: 'ks__toc', 'aria-label': t('dev.ui.toc') }, ids.map(id => h('a', { class: 'chip', href: `#ks-${id}` }, t(`dev.ui.section.${id}`))))),

    section('colors', 'palette',
      h('div', { class: 'swatches' }, SWATCHES.map(v =>
        h('div', { class: 'swatch' },
          h('div', { class: 'swatch__chip', style: `background: var(${v})` }),
          h('div', { class: 'swatch__meta' }, h('b', null, v.slice(2)), getComputedStyle(document.documentElement).getPropertyValue(v).trim()))))),

    section('type', 'info',
      h('div', { class: 'ks-type' },
        h('p', { class: 'eyebrow' }, t('dev.ui.type_eyebrow')),
        h('h1', null, t('dev.ui.type_h1')),
        h('h2', null, t('dev.ui.type_h2')),
        h('h3', null, t('dev.ui.type_h3')),
        h('p', { class: 'lead' }, t('dev.ui.type_lead')),
        h('p', null, t('dev.ui.type_body')),
        h('p', { class: 'caption' }, t('dev.ui.type_caption')),
        h('p', { class: 'num', style: 'font-size: var(--fs-num); color: var(--navy)' }, formatNumber(12.5)))),

    section('buttons', 'plus',
      button({ label: t('dev.ui.btn_log'), icon: 'plus', size: 'lg', block: true }),
      button({ label: t('dev.ui.btn_sun'), icon: 'sparkles', variant: 'sun', size: 'lg', block: true }),
      h('div', { class: 'row row--wrap' },
        loadingBtn,
        button({ label: t('dev.ui.btn_secondary'), variant: 'secondary' }),
        button({ label: t('dev.ui.btn_ghost'), variant: 'ghost', iconAfter: 'arrowRight' })),
      h('div', { class: 'row row--wrap' },
        button({ label: t('dev.ui.btn_small'), size: 'sm', icon: 'check' }),
        button({ label: t('dev.ui.btn_disabled'), disabled: true })),
      card({ tone: 'navy', title: t('dev.ui.on_dark') },
        h('div', { class: 'row row--wrap' }, button({ label: t('dev.ui.btn_on_dark'), variant: 'onDark' }), langSwitch('dark'))),
      h('div', { class: 'row' }, h('span', { class: 'field__label' }, t('common.language.label')), langSwitch('light'))),

    section('cards', 'home',
      card({ icon: 'map', eyebrow: t('dev.ui.card_eyebrow'), title: t('dev.ui.card_title'), text: t('dev.ui.card_text') },
        progressBar(0.42, t('dev.ui.card_title')),
        h('p', { class: 'caption' }, t('dev.ui.card_meta'))),
      h('div', { class: 'grid-3' },
        statCard({ label: t('dev.ui.stat_streak'), value: '5', unit: t('dev.ui.stat_weeks_unit'), icon: 'flame' }),
        statCard({ label: t('dev.ui.stat_weeks'), value: '7', icon: 'calendar' }),
        statCard({ label: t('dev.ui.stat_joker'), value: t('dev.ui.stat_joker_ready'), icon: 'star', tone: 'sun' })),
      card({ tone: 'sea', icon: 'flag', title: t('dev.ui.card_sea_title'), text: t('dev.ui.card_sea_text') }),
      card({ tone: 'sun', icon: 'sparkles', title: t('dev.ui.card_sun_title'), text: t('dev.ui.card_sun_text') }),
      card({ href: '/dev/ui#ks-cards', icon: 'help', title: t('dev.ui.card_link_title'), text: t('dev.ui.card_link_text') })),

    section('buoys', 'lifeBuoy',
      h('div', { class: 'ks-buoys' }, ...small, md),
      card({ title: t('dev.ui.buoy_pair_title'), class: 'center' }, pairHost, h('div', { class: 'row', style: 'justify-content:center' }, addPas))),

    section('avatars', 'users',
      h('div', { class: 'ks-avatars' }, AVATAR_KEYS.map(k => h('figure', null, avatar(k, { size: 'lg' }), h('figcaption', null, avatarName(k))))),
      h('h3', null, t('dev.ui.who_was_there')),
      h('div', { class: 'row row--wrap', style: '--row-gap: var(--sp-1)' },
        avatarToggle({ key: 'seal', name: t('dev.ui.sample_ida'), pressed: true }),
        avatarToggle({ key: 'gull', name: t('dev.ui.sample_dad'), pressed: false }),
        avatarToggle({ key: 'opti-blue', name: t('dev.ui.sample_noah'), pressed: true })),
      h('div', { class: 'row' },
        avatar('seal', { size: 'sm', dot: true, label: t('dev.ui.sample_ida') }),
        avatar('gull', { size: 'sm', label: t('dev.ui.sample_dad') }),
        avatar('opti-blue', { size: 'sm', dot: true, label: t('dev.ui.sample_noah') }),
        h('span', { class: 'caption' }, t('dev.ui.dot_hint'))),
      h('h3', { id: 'ks-pick' }, t('common.avatar.pick')),
      avatarPicker('seal', () => {}, 'ks-pick')),

    section('forms', 'settings',
      segmented,
      choices,
      h('label', { class: 'field' }, h('span', { class: 'field__label' }, t('dev.ui.field_name')), h('input', { class: 'input', type: 'text', placeholder: t('dev.ui.field_name_ph'), maxlength: '20' }), h('span', { class: 'field__hint' }, t('dev.ui.field_name_hint'))),
      h('label', { class: 'field' }, h('span', { class: 'field__label' }, t('dev.ui.field_day')),
        h('select', { class: 'select' }, [1, 2, 3, 4, 5, 6, 7].map(d => h('option', { value: String(d) }, t(`dev.ui.day_${d}`))))),
      h('label', { class: 'field' }, h('span', { class: 'field__label' }, t('dev.ui.field_ifthen')), h('textarea', { class: 'textarea', maxlength: '120', placeholder: t('dev.ui.field_ifthen_ph') }), h('span', { class: 'field__hint' }, t('dev.ui.field_ifthen_hint'))),
      h('label', { class: 'field' }, h('span', { class: 'field__label' }, t('dev.ui.field_code')), h('input', { class: 'input input--code', inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '6', placeholder: '123456' })),
      h('div', { class: 'switch-row' }, h('span', { id: 'ks-switch-l', class: 'field__label' }, t('dev.ui.switch_label')), sw),
      h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: true }), h('span', null, t('dev.ui.check_label')))),

    section('status', 'info',
      notice(t('dev.ui.notice_sea')),
      notice(t('dev.ui.notice_sun'), { tone: 'sun', icon: 'star' }),
      notice(t('dev.ui.notice_kelp'), { tone: 'kelp', icon: 'check' }),
      h('div', { class: 'row row--wrap' },
        h('span', { class: 'chip' }, t('dev.ui.chip_blue')),
        h('span', { class: 'chip chip--navy' }, t('dev.ui.chip_navy')),
        h('span', { class: 'chip chip--sun' }, icon('star'), t('dev.ui.chip_sun')),
        h('span', { class: 'chip chip--kelp' }, icon('check'), t('dev.ui.chip_kelp')),
        h('span', { class: 'chip chip--muted' }, t('dev.ui.chip_muted'))),
      h('div', { class: 'stack stack--sm' },
        h('div', { class: 'row row--between small' }, h('strong', null, t('dev.ui.crew_wayfarer')), h('span', { class: 'muted' }, t('dev.ui.crew_pct', { pct: 70 }))),
        progressBar(0.7, t('dev.ui.crew_wayfarer')),
        h('div', { class: 'row row--between small' }, h('strong', null, t('dev.ui.crew_feva')), h('span', { class: 'muted' }, t('dev.ui.crew_pct', { pct: 55 }))),
        progressBar(0.55, t('dev.ui.crew_feva'), 'sun'))),

    section('overlays', 'sparkles',
      h('div', { class: 'grid-2' },
        button({ label: t('dev.ui.open_sheet'), variant: 'secondary', icon: 'chevronDown', onClick: () => openSampleSheet() }),
        button({ label: t('dev.ui.toast_btn'), variant: 'secondary', icon: 'check', onClick: () => toast(t('dev.ui.toast_success'), { tone: 'success' }) }),
        button({ label: t('dev.ui.toast_offline_btn'), variant: 'secondary', icon: 'wifiOff', onClick: () => toast(t('dev.ui.toast_offline'), { tone: 'offline' }) }),
        button({ label: t('dev.ui.celebrate_small'), variant: 'secondary', icon: 'sailboat', onClick: () => void celebrate({ title: t('dev.ui.celebrate_small_title'), text: t('dev.ui.celebrate_small_text') }) }),
        button({ label: t('dev.ui.celebrate_big'), variant: 'sun', icon: 'sparkles', onClick: () => void celebrate({ title: t('dev.ui.celebrate_big_title'), text: t('dev.ui.celebrate_big_text'), big: true }) }))),

    section('states', 'waves',
      card({ tone: 'flat' }, emptyState({ title: t('dev.ui.empty_title'), text: t('dev.ui.empty_text'), action: button({ label: t('dev.ui.btn_log'), icon: 'plus' }) })),
      card({ tone: 'flat' }, loadingState()),
      card({ tone: 'flat' }, errorState(new ApiError(0, 'network', 'common.error.offline'), () => toast(t('dev.ui.retry_clicked')))),
      skeleton([96, 56])),

    section('badges', 'award',
      h('div', { class: 'grid-3' },
        h('div', { class: 'medal' }, t('dev.ui.badge_first')),
        h('div', { class: 'medal medal--new' }, t('dev.ui.badge_long')),
        h('div', { class: 'medal medal--locked', 'aria-label': t('dev.ui.badge_locked') }, '?')))))
}

function openSampleSheet(): void {
  const who = h('div', { class: 'row row--wrap', style: '--row-gap: var(--sp-1)' },
    avatarToggle({ key: 'seal', name: t('dev.ui.sample_ida'), pressed: true }),
    avatarToggle({ key: 'gull', name: t('dev.ui.sample_dad'), pressed: true }))
  const choices = h('div', { class: 'grid-2' },
    h('button', { class: 'choice', type: 'button', 'aria-pressed': 'true' }, h('span', { class: 'choice__title' }, t('dev.ui.pas_a')), h('span', { class: 'choice__sub' }, t('dev.ui.pas_a_sub'))),
    h('button', { class: 'choice', type: 'button', 'aria-pressed': 'false' }, h('span', { class: 'choice__title' }, t('dev.ui.pas_b')), h('span', { class: 'choice__sub' }, t('dev.ui.pas_b_sub'))))
  pressToggle(choices)
  openSheet({
    title: t('dev.ui.sheet_title'),
    content: h('div', { class: 'stack stack--lg' },
      h('div', { class: 'stack stack--sm' }, h('h3', null, t('dev.ui.sheet_which')), choices),
      h('div', { class: 'stack stack--sm' }, h('h3', null, t('dev.ui.who_was_there')), who)),
    footer: close => button({ label: t('dev.ui.btn_save'), size: 'lg', block: true, icon: 'check', onClick: () => { close(); void celebrate({ title: t('dev.ui.celebrate_small_title'), text: t('dev.ui.celebrate_small_text') }) } }),
  })
}
