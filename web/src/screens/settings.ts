// Settings (spec 4.9): language, reminders and anchor days, invite a co-parent, pause or leave, export,
// delete the family (typed name), privacy text, "Noget virker ikke" and "Nyt i appen".
// A young person (15+) has no family settings here, only language and the links.

import './family.css'
import { del, get, patch, post } from '../api'
import { clearMe, getMe, isLocalOrTest } from '../state'
import { h, icon } from '../dom'
import { t, weekdayName } from '../i18n'
import { disablePush, enablePush, pushState, type PushState } from '../offline/pwa'
import { navigate } from '../router'
import { button } from '../ui/button'
import { card, notice } from '../ui/card'
import { langSwitch } from '../ui/langswitch'
import { errorState, skeleton } from '../ui/states'
import { openSheet } from '../ui/sheet'
import { toast } from '../ui/toast'
import { confirmSheet } from './confirm'
import { switchBtn } from './family'

interface Fam {
  id: string; display_name: string; status: string
  anchor1_dow: number | null; anchor1_text: string | null; anchor2_dow: number | null; anchor2_text: string | null
  reminders_enabled: boolean; daily_reminders: boolean; reminder_time_weekday: string | null; reminder_time_weekend: string | null; weekly_email_enabled: boolean
}

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)
  const guardian = getMe().principal.kind === 'guardian'

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([90, 220, 120]))
    try {
      const fam = guardian ? (await get<{ family: Fam }>('/api/family')).family : null
      const push = guardian ? await pushState() : 'unsupported'
      paint(fam, push)
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  const save = async (change: Record<string, unknown>) => {
    await patch('/api/family', change)
    toast(t('settings.saved'), { tone: 'success', duration: 1800 })
  }

  function paint(fam: Fam | null, push: PushState): void {
    const sections: (HTMLElement | null)[] = [
      h('h1', { class: 'page__title' }, t('settings.title')),
      card({ title: t('settings.language'), icon: 'globe', level: 2 }, langSwitch('light')),
    ]
    if (fam) sections.push(remindersCard(fam, push), coparentCard(), statusCard(fam), exportCard(), deleteCard(fam))
    sections.push(linksCard())
    view.replaceChildren(...sections.filter((s): s is HTMLElement => s !== null))
  }

  // ── Reminders ────────────────────────────────────────────────────────
  function remindersCard(fam: Fam, push: PushState): HTMLElement {
    const days = [1, 2, 3, 4, 5, 6, 7]
    const anchor = (n: 1 | 2) => {
      const dow = (fam as unknown as Record<string, number | null>)[`anchor${n}_dow`]
      const txt = (fam as unknown as Record<string, string | null>)[`anchor${n}_text`]
      const sel = h('select', { class: 'select', id: `s-dow-${n}`, 'aria-label': t('settings.anchor_day', { n }) },
        days.map(d => h('option', { value: String(d), selected: d === dow }, weekdayName(d)))) as HTMLSelectElement
      sel.addEventListener('change', () => void save({ [`anchor${n}_dow`]: Number(sel.value) }).catch(() => toast(t('common.error.generic'))))
      const input = h('input', { class: 'input', type: 'text', maxlength: '120', value: txt ?? '', 'aria-label': t('settings.anchor_text', { n }), placeholder: t('onboarding.pledge.if_placeholder') }) as HTMLInputElement
      input.addEventListener('change', () => void save({ [`anchor${n}_text`]: input.value.trim() || null }).catch(() => toast(t('common.error.generic'))))
      return h('div', { class: 'stack stack--sm' }, h('span', { class: 'field__label' }, t('settings.anchor_n', { n })), sel, input)
    }
    const time = (key: 'reminder_time_weekday' | 'reminder_time_weekend', label: string) => {
      const input = h('input', { class: 'input', type: 'time', id: `s-${key}`, value: fam[key] ?? '' }) as HTMLInputElement
      input.addEventListener('change', () => { if (input.value) void save({ [key]: input.value }).catch(() => toast(t('common.error.generic'))) })
      return h('div', { class: 'field' }, h('label', { class: 'field__label', for: `s-${key}` }, label), input)
    }
    const dailySwitch = switchBtn(fam.daily_reminders && fam.reminders_enabled, 's-daily', on => save({ daily_reminders: on }), !fam.reminders_enabled)
    return card({ title: t('settings.reminders'), icon: 'clock', level: 2 },
      h('div', { class: 'switch-row' }, h('span', { id: 's-rem' }, t('settings.reminders_on')),
        switchBtn(fam.reminders_enabled, 's-rem', async on => { await save({ reminders_enabled: on }); dailySwitch.disabled = !on; if (!on) dailySwitch.setAttribute('aria-checked', 'false') })),
      h('p', { class: 'small muted' }, t('settings.reminders_hint')),
      h('div', { class: 'switch-row' }, h('span', { id: 's-daily' }, t('settings.daily')), dailySwitch),
      h('p', { class: 'small muted' }, t('settings.daily_hint')),
      anchor(1), anchor(2),
      h('div', { class: 'grid-2' }, time('reminder_time_weekday', t('settings.time_weekday')), time('reminder_time_weekend', t('settings.time_weekend'))),
      h('div', { class: 'switch-row' }, h('span', { id: 's-mail' }, t('settings.weekly_mail')),
        switchBtn(fam.weekly_email_enabled, 's-mail', on => save({ weekly_email_enabled: on }))),
      pushRow(push))
  }

  /** Push on this device: only offered where it can work, and only asks when pressed. */
  function pushRow(state: PushState): HTMLElement {
    if (state === 'needs_install') return h('a', { class: 'btn btn--secondary btn--block', href: '/installer' }, icon('smartphone'), h('span', null, t('settings.push_install')))
    if (state === 'unsupported' || state === 'server_off') return h('p', { class: 'small muted' }, t(state === 'server_off' ? 'settings.push_server_off' : 'settings.push_unsupported'))
    if (state === 'denied') return notice(t('install.push.denied'), { icon: 'info' })
    if (state === 'on') return h('div', { class: 'switch-row' }, h('span', { id: 's-push' }, t('settings.push_on')),
      switchBtn(true, 's-push', async () => { await disablePush(); void load() }))
    return button({ label: t('install.push.button'), variant: 'secondary', block: true, icon: 'sparkles', onClick: async () => {
      try { const next = await enablePush(); toast(t(next === 'on' ? 'install.push.enabled' : 'install.push.not_enabled')) } catch { toast(t('common.error.generic')) }
      void load()
    } })
  }

  // ── Co-parent ────────────────────────────────────────────────────────
  function coparentCard(): HTMLElement {
    const email = h('input', { class: 'input', id: 's-co', type: 'email', autocomplete: 'off', inputmode: 'email', placeholder: t('settings.coparent_placeholder') }) as HTMLInputElement
    const out = h('div', { class: 'stack stack--sm', 'aria-live': 'polite' })
    const send = button({ label: t('settings.coparent_send'), block: true, icon: 'messageCircle', onClick: async () => {
      out.replaceChildren()
      if (!/.+@.+\..+/.test(email.value.trim())) { out.append(notice(t('settings.coparent_err'), { icon: 'info' })); return }
      try {
        const res = await post<{ mail_sent: boolean; dev_url?: string }>('/api/family/coparent-invite', { email: email.value.trim() })
        email.value = ''
        out.append(notice(t(res.mail_sent ? 'settings.coparent_sent' : 'settings.coparent_saved'), { icon: 'check', tone: 'kelp' }))
        if (res.dev_url && isLocalOrTest()) out.append(h('a', { class: 'small', href: res.dev_url, 'data-testid': 'dev-invite-url' }, res.dev_url))
      } catch { out.append(notice(t('common.error.generic'), { icon: 'info' })) }
    } })
    return card({ title: t('settings.coparent'), icon: 'users', text: t('settings.coparent_text'), level: 2 },
      h('div', { class: 'field' }, h('label', { class: 'field__label', for: 's-co' }, t('settings.coparent_label')), email), send, out)
  }

  // ── Pause / leave ────────────────────────────────────────────────────
  function statusCard(fam: Fam): HTMLElement {
    const paused = fam.status === 'paused'
    return card({ title: t('settings.pause'), icon: 'anchor', text: t(paused ? 'settings.paused_text' : 'settings.pause_text'), level: 2 },
      button({ label: t(paused ? 'settings.resume' : 'settings.pause_button'), variant: 'secondary', block: true,
        onClick: async () => { await post('/api/family/status', { status: paused ? 'active' : 'paused' }).catch(() => toast(t('common.error.generic'))); void load() } }),
      button({ label: t('settings.leave'), variant: 'ghost', block: true, onClick: () => confirmSheet({
        title: t('settings.leave_title'), text: t('settings.leave_text'), confirmLabel: t('settings.leave_confirm'),
        onConfirm: async () => { await post('/api/family/status', { status: 'left' }); void load() },
      }) }))
  }

  // ── Export ───────────────────────────────────────────────────────────
  function exportCard(): HTMLElement {
    return card({ title: t('settings.export'), icon: 'download', text: t('settings.export_text'), level: 2 },
      h('div', { class: 'grid-2' },
        h('a', { class: 'btn btn--secondary', href: '/api/family/export?format=json', download: 'vinterpas.json', 'data-reload': '' }, h('span', null, 'JSON')),
        h('a', { class: 'btn btn--secondary', href: '/api/family/export?format=csv', download: 'vinterpas.csv', 'data-reload': '' }, h('span', null, 'CSV'))))
  }

  // ── Delete ───────────────────────────────────────────────────────────
  function deleteCard(fam: Fam): HTMLElement {
    return h('section', { class: 'danger-zone' },
      h('h2', { class: 'card__title' }, t('settings.delete')),
      h('p', { class: 'small muted' }, t('settings.delete_text')),
      button({ label: t('settings.delete_button'), variant: 'secondary', block: true, onClick: () => {
        const input = h('input', { class: 'input', id: 's-del', type: 'text', autocomplete: 'off', 'aria-label': t('settings.delete_type', { name: fam.display_name }) }) as HTMLInputElement
        confirmSheet({
          title: t('settings.delete_title'), text: t('settings.delete_confirm_text', { name: fam.display_name }), confirmLabel: t('settings.delete_confirm'),
          extra: h('div', { class: 'field' }, h('label', { class: 'field__label', for: 's-del' }, t('settings.delete_type', { name: fam.display_name })), input),
          onConfirm: async () => {
            if (input.value.trim().toLowerCase() !== fam.display_name.trim().toLowerCase()) { toast(t('settings.delete_mismatch')); return false }
            await del('/api/family', { confirm_name: input.value.trim() })
            clearMe()
            navigate('/', { replace: true })
          },
        })
      } }))
  }

  // ── Links ────────────────────────────────────────────────────────────
  function linksCard(): HTMLElement {
    const row = (iconName: Parameters<typeof icon>[0], label: string, o: { href?: string; onClick?: () => void }) => {
      const inner = [h('span', { class: 'list__icon', 'aria-hidden': 'true' }, icon(iconName)), h('span', { class: 'list__label' }, label), h('span', { class: 'list__chev', 'aria-hidden': 'true' }, icon('chevronRight'))]
      return o.href ? h('a', { class: 'list__item', href: o.href }, inner) : h('button', { class: 'list__item', type: 'button', onClick: o.onClick }, inner)
    }
    return h('nav', { class: 'list', 'aria-label': t('settings.links') },
      row('shield', t('settings.privacy'), { onClick: () => openSheet({ title: t('settings.privacy'), content: privacyText() }) }),
      row('bug', t('settings.bug'), { href: '/fejl' }),
      row('sparkles', t('settings.news'), { onClick: () => openSheet({ title: t('settings.news'), content: h('ul', { class: 'bullets' }, [1, 2, 3].map(n => h('li', null, icon('check'), h('span', null, t(`settings.news_${n}`))))) }) }),
      row('help', t('common.nav.help'), { href: '/hjaelp' }))
  }

  void load()
}

/** The privacy text (also shown in onboarding): what is kept, who sees it, and your rights. */
function privacyText(): HTMLElement {
  return h('div', { class: 'stack' },
    h('p', { class: 'lead' }, t('onboarding.privacy.lead')),
    h('ul', { class: 'bullets' }, [1, 2, 3, 4, 5].map(n => h('li', null, icon('check'), h('span', null, t(`onboarding.privacy.p${n}`))))),
    h('h3', null, t('onboarding.privacy.kids_toggle')),
    ...[1, 2, 3, 4].map(n => h('p', null, t(`onboarding.privacy.k${n}`))))
}
