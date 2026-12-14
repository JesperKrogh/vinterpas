// Family → Sejlere (spec 4.15): sailors with age, devices and reminders, "Giv appen på egen enhed"
// (QR + 6-digit code), adults and guests. Guardians only; the API checks again.

import './family.css'
import { del, get, patch, post } from '../api'
import { h, icon, raw } from '../dom'
import { formatDate, t } from '../i18n'
import { avatar } from '../ui/avatar'
import { button } from '../ui/button'
import { notice } from '../ui/card'
import { emptyState, errorState, skeleton } from '../ui/states'
import { openSheet } from '../ui/sheet'
import { toast } from '../ui/toast'
import { confirmSheet } from './confirm'
import { openParticipantForm } from './participantForm'

interface Device { id: string; label: string; created_at: string; last_seen_at: string | null; push_allowed: boolean }
interface Member {
  id: string; kind: 'sailor' | 'adult' | 'guest'; account_type: string; nickname: string; avatar_key: string
  birth_year: number | null; birth_month: number | null; status: string; devices: Device[]; age: number | null; offer_own_account: boolean
}
interface FamilyData {
  family: { id: string; display_name: string; status: string }
  guardians: { id: string; first_name: string; role: string }[]
  participants: Member[]
}

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)
  const load = async () => {
    view.replaceChildren(skeleton([110, 180, 90]))
    try {
      paint(await get<FamilyData>('/api/family'))
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  function paint(data: FamilyData): void {
    const sailors = data.participants.filter(p => p.kind === 'sailor')
    // A parent's own participant is listed once, under Parents.
    const others = data.participants.filter(p => p.kind !== 'sailor' && p.account_type !== 'guardian')
    view.replaceChildren(
      h('div', { class: 'stack stack--sm' }, h('h1', { class: 'page__title' }, data.family.display_name), h('p', { class: 'page__lead' }, t('family.lead'))),
      // Desktop: sailors on the left, the other people beside them (ADR-022); a plain stack on a phone.
      h('div', { class: 'split family-cols' },
      h('section', { class: 'stack', 'aria-labelledby': 'sailors-h' },
        h('div', { class: 'section-title' }, h('h2', { id: 'sailors-h' }, t('family.sailors'))),
        sailors.length ? sailors.map(s => sailorCard(s)) : emptyState({ art: 'calm', title: t('family.no_sailors.title'), text: t('family.no_sailors.text') }),
        button({ label: t('family.add_sailor'), icon: 'plus', block: true, onClick: () => openParticipantForm({ kind: 'sailor', onSubmit: async p => { await post('/api/family/participants', p); void load() } }) })),
      h('div', { class: 'stack stack--lg' },
      h('section', { class: 'stack', 'aria-labelledby': 'others-h' },
        h('div', { class: 'section-title' }, h('h2', { id: 'others-h' }, t('family.others'))),
        h('p', { class: 'small muted' }, t('family.others_hint')),
        others.length ? h('div', { class: 'list' }, others.map(o => otherRow(o))) : null,
        button({ label: t('family.add_other'), icon: 'plus', variant: 'secondary', block: true, onClick: () => openParticipantForm({ kind: 'other', onSubmit: async p => { await post('/api/family/participants', p); void load() } }) })),
      h('section', { class: 'stack', 'aria-labelledby': 'guard-h' },
        h('div', { class: 'section-title' }, h('h2', { id: 'guard-h' }, t('family.guardians'))),
        h('div', { class: 'list' }, data.guardians.map(g => h('div', { class: 'list__item' },
          h('span', { class: 'list__icon', 'aria-hidden': 'true' }, icon('user')), h('span', { class: 'list__label' }, g.first_name),
          h('span', { class: 'list__meta' }, t(g.role === 'primary' ? 'family.role_primary' : 'family.role_secondary'))))),
        h('a', { class: 'btn btn--ghost btn--block', href: '/indstillinger' }, icon('settings'), h('span', null, t('family.to_settings')))))))
  }

  function sailorCard(s: Member): HTMLElement {
    const paused = s.status === 'paused'
    return h('article', { class: 'card person', 'aria-label': s.nickname },
      h('div', { class: 'person__head' }, avatar(s.avatar_key, { size: 'lg' }),
        h('div', null,
          h('div', { class: 'person__name' }, s.nickname),
          h('div', { class: 'person__meta' }, s.age !== null ? t('family.age', { n: s.age }) : '', paused ? ` · ${t('family.paused')}` : '')),
        h('button', { class: 'btn btn--remove btn--sm', type: 'button', onClick: () => removeSheet(s) }, h('span', null, t('family.remove')))),
      s.offer_own_account ? notice(t('family.own_account', { name: s.nickname }), { icon: 'sparkles', tone: 'sun' }) : null,
      h('div', { class: 'stack stack--sm' },
        h('h3', { class: 'field__label' }, t('family.devices')),
        s.devices.length
          ? s.devices.map(d => deviceRow(s, d))
          : h('p', { class: 'small muted' }, t('family.no_devices', { name: s.nickname }))),
      button({ label: t('family.give_device', { name: s.nickname }), variant: 'secondary', block: true, icon: 'smartphone', onClick: () => void pairSheet(s) }),
      h('div', { class: 'switch-row' }, h('span', { id: `pause-${s.id}` }, t('family.pause_label')),
        switchBtn(paused, `pause-${s.id}`, async on => { await patch(`/api/family/participants/${s.id}`, { status: on ? 'paused' : 'active' }); void load() })))
  }

  function deviceRow(s: Member, d: Device): HTMLElement {
    return h('div', { class: 'device' },
      h('div', { class: 'device__top' },
        h('div', null, h('div', { class: 'device__label' }, d.label),
          h('div', { class: 'device__meta' }, t('family.device_paired', { date: formatDate(d.created_at, 'short') }), d.last_seen_at ? ` · ${t('family.device_seen', { date: formatDate(d.last_seen_at, 'short') })}` : '')),
        h('button', { class: 'btn btn--remove btn--sm', type: 'button', onClick: () => confirmSheet({
          title: t('family.revoke.title', { label: d.label }), text: t('family.revoke.text', { name: s.nickname }), confirmLabel: t('family.revoke.confirm'),
          onConfirm: async () => { await del(`/api/devices/${d.id}`); void load() },
        }) }, h('span', null, t('family.revoke.button')))),
      h('div', { class: 'switch-row' }, h('span', { id: `push-${d.id}`, class: 'small' }, t('family.push_label')),
        switchBtn(d.push_allowed, `push-${d.id}`, async on => { await patch(`/api/devices/${d.id}`, { push_allowed: on }) })))
  }

  function otherRow(o: Member): HTMLElement {
    return h('div', { class: 'list__item' }, avatar(o.avatar_key, { size: 'sm' }),
      h('span', { class: 'list__label' }, o.nickname), h('span', { class: 'list__meta' }, t(o.kind === 'guest' ? 'family.guest' : 'family.adult')),
      // A parent's own participant (and a youth account) can't be removed here; the API refuses it.
      o.account_type === 'guardian' || o.account_type === 'youth'
        ? null
        : h('button', { class: 'btn btn--remove btn--sm', type: 'button', onClick: () => removeSheet(o) }, h('span', null, t('family.remove'))))
  }

  function removeSheet(m: Member): void {
    confirmSheet({
      title: t('family.remove_title', { name: m.nickname }), text: t(m.kind === 'sailor' ? 'family.remove_text_sailor' : 'family.remove_text_other', { name: m.nickname }),
      confirmLabel: t('family.remove_confirm'),
      onConfirm: async () => { await del(`/api/family/participants/${m.id}`); void load() },
    })
  }

  async function pairSheet(s: Member): Promise<void> {
    const res = await post<{ code: string; qr_svg: string; url: string; expires_at: string }>(`/api/family/participants/${s.id}/pairing-code`).catch(err => { toast(t('common.error.generic')); throw err })
    openSheet({
      title: t('family.pair.title', { name: s.nickname }),
      onClose: () => void load(),
      content: h('div', { class: 'stack' },
        h('p', null, t('family.pair.steps', { name: s.nickname })),
        h('div', { class: 'card card--sea pair-card' },
          h('div', { class: 'pair-card__qr', role: 'img', 'aria-label': t('family.pair.qr_label') }, raw(res.qr_svg)),
          h('p', { class: 'small muted' }, t('family.pair.or_code')),
          h('div', { class: 'pair-card__code', 'aria-label': res.code.split('').join(' ') }, res.code)),
        h('p', { class: 'small muted' }, t('family.pair.expiry')),
        notice(t('family.pair.ios'), { icon: 'smartphone' }),
        h('p', { class: 'small muted' }, t('family.pair.url', { url: new URL(res.url).host + '/barn' })),
        ),
    })
  }

  void load()
}

/** An on/off switch button (role=switch). Reverts and tells the user if the change doesn't go through. */
export function switchBtn(on: boolean, labelledBy: string, onChange: (on: boolean) => Promise<void>, disabled = false): HTMLButtonElement {
  const b = h('button', { class: 'switch', type: 'button', role: 'switch', 'aria-checked': String(on), 'aria-labelledby': labelledBy }) as HTMLButtonElement
  b.disabled = disabled
  b.addEventListener('click', async () => {
    const next = b.getAttribute('aria-checked') !== 'true'
    b.setAttribute('aria-checked', String(next))
    b.disabled = true
    try { await onChange(next) } catch { b.setAttribute('aria-checked', String(!next)); toast(t('common.error.generic')) } finally { b.disabled = false }
  })
  return b
}
