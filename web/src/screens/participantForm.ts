// The "add a sailor / adult / guest" form, used by onboarding (step 4) and Family.
// It only collects and validates; the caller decides what to do with the data.

import './family.css'
import { ApiError } from '../api'
import { today } from '../clock'
import { h } from '../dom'
import { t, tOr } from '../i18n'
import { avatarPicker, type AvatarKey } from '../ui/avatar'
import { button, withLoading } from '../ui/button'
import { notice } from '../ui/card'
import { openSheet } from '../ui/sheet'

export type NewKind = 'sailor' | 'adult' | 'guest'

export interface NewParticipant {
  kind: NewKind
  nickname: string
  avatar_key: AvatarKey
  birth_year?: number
  birth_month?: number
  consent?: boolean
}

/** Completed years at month precision, like the API. */
export function ageFrom(year: number, month: number): number {
  const [y, m] = today().split('-').map(Number)
  return y - year - (m < month ? 1 : 0)
}

/** Open the sheet. `onSubmit` may throw (ApiError texts are shown); the sheet closes when it resolves. */
export function openParticipantForm(o: { kind: 'sailor' | 'other'; onSubmit: (p: NewParticipant) => Promise<void> }): void {
  let kind: NewKind = o.kind === 'sailor' ? 'sailor' : 'adult'
  let avatarKey: AvatarKey = o.kind === 'sailor' ? 'opti-blue' : 'anchor'
  const thisYear = Number(today().slice(0, 4))

  const nick = h('input', { class: 'input', id: 'pf-nick', type: 'text', maxlength: '20', minlength: '2', autocomplete: 'off', autocapitalize: 'words', placeholder: t(`family.form.placeholder_${o.kind}`) }) as HTMLInputElement
  const month = h('select', { class: 'select', id: 'pf-month', 'aria-label': t('family.form.birth_month') },
    h('option', { value: '' }, t('family.form.month')),
    Array.from({ length: 12 }, (_, i) => h('option', { value: String(i + 1) }, new Intl.DateTimeFormat(document.documentElement.lang || 'da', { month: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2024, i, 1)))))) as HTMLSelectElement
  const year = h('select', { class: 'select', id: 'pf-year', 'aria-label': t('family.form.birth_year') },
    h('option', { value: '' }, t('family.form.year')),
    Array.from({ length: thisYear - 2005 + 1 }, (_, i) => String(thisYear - i)).filter(y => Number(y) <= 2024).map(y => h('option', { value: y }, y))) as HTMLSelectElement
  const consent = h('input', { type: 'checkbox', id: 'pf-consent' }) as HTMLInputElement
  const young = h('div', { hidden: true }, notice(t('family.form.under8'), { icon: 'info', tone: 'sun' }))
  const error = h('div', { hidden: true, role: 'alert' })

  const onBirth = () => {
    const y = Number(year.value)
    const m = Number(month.value)
    young.hidden = !(y && m && ageFrom(y, m) < 8)
  }
  month.addEventListener('change', onBirth)
  year.addEventListener('change', onBirth)

  const kindSwitch = h('div', { class: 'segmented', role: 'group', 'aria-label': t('family.form.kind_label'), hidden: o.kind === 'sailor' },
    (['adult', 'guest'] as const).map(k => h('button', {
      type: 'button', 'aria-pressed': String(k === kind),
      onClick: (ev: Event) => {
        kind = k
        ;(ev.currentTarget as HTMLElement).parentElement!.querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-pressed', String((['adult', 'guest'] as const)[i] === kind)))
        hint.textContent = t(`family.form.kind_hint_${k}`)
      },
    }, t(`family.form.kind_${k}`))))
  const hint = h('p', { class: 'small muted' }, t('family.form.kind_hint_adult'))

  const save = button({ label: t('family.form.add'), size: 'lg', block: true, icon: 'plus', type: 'submit' })
  const form = h('form', { class: 'stack', novalidate: true, onSubmit: async (ev: Event) => {
    ev.preventDefault()
    error.hidden = true
    const nickname = nick.value.trim()
    const fail = (key: string) => { error.replaceChildren(notice(t(key), { icon: 'info' })); error.hidden = false }
    if (nickname.length < 2) return fail('family.form.err_nick')
    const p: NewParticipant = { kind, nickname, avatar_key: avatarKey }
    if (kind === 'sailor') {
      if (!year.value || !month.value) return fail('family.form.err_birth')
      if (!consent.checked) return fail('family.form.err_consent')
      Object.assign(p, { birth_year: Number(year.value), birth_month: Number(month.value), consent: true })
    }
    try {
      await withLoading(save, () => o.onSubmit(p))
      sheet.close()
    } catch (err) {
      const key = err instanceof ApiError ? err.messageKey : 'common.error.generic'
      error.replaceChildren(notice(tOr(key, t('common.error.generic')), { icon: 'info' }))
      error.hidden = false
    }
  } },
    kindSwitch, o.kind === 'sailor' ? null : hint,
    h('div', { class: 'field' }, h('label', { class: 'field__label', for: 'pf-nick' }, t('family.form.nickname')), nick, h('span', { class: 'field__hint' }, t('family.form.nickname_hint'))),
    h('div', { class: 'field' }, h('span', { class: 'field__label', id: 'pf-avatar' }, t('family.form.avatar')), avatarPicker(avatarKey, k => { avatarKey = k }, 'pf-avatar')),
    o.kind === 'sailor' ? [
      h('div', { class: 'field' }, h('span', { class: 'field__label' }, t('family.form.birth')), h('div', { class: 'grid-2' }, month, year), h('span', { class: 'field__hint' }, t('family.form.birth_hint'))),
      young,
      h('label', { class: 'check' }, consent, h('span', { class: 'small' }, t('family.form.consent'))),
    ] : null,
    error, save)

  const sheet = openSheet({ title: t(o.kind === 'sailor' ? 'family.form.title_sailor' : 'family.form.title_other'), content: form, initialFocus: '#pf-nick' })
}
