// Pilotstatus (spec 1b point 7): counts and shares only, no names and no
// per-family scores, plus the latest feedback and a CSV download.

import './more.css'
import { get } from '../api'
import { h } from '../dom'
import { formatDate, formatNumber, getLocale, t, tOr } from '../i18n'
import { card, statCard } from '../ui/card'
import { button } from '../ui/button'
import { errorState, skeleton } from '../ui/states'
import { pct, select, tourName, type TourRow } from './adminShared'

interface Feedback { kind: string; week_seq: number | null; choice: string | null; scores: Record<string, number> | null; free_text: string | null; created_at: string }
interface Pilot {
  tour: { id: string; key: string; name_da: string; name_en: string }
  families: number
  invitations: { pending: number; sent: number; used: number; expired: number }
  activation: { with_session: number; share: number; median_hours_to_first_session: number | null }
  child_devices: { families_with_child_account: number; families_with_paired_device: number; share: number }
  push: { families_with_push: number; share: number }
  bug_reports: { count: number; latest: { created_at: string; free_text: string; tech_context: Record<string, unknown> | null }[] }
  feedback: { latest: Feedback[]; weekly_choices: Record<string, number>; fun: Record<string, number> }
}

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)
  let tourId = ''
  let tours: TourRow[] = []

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([80, 160, 160]))
    try {
      if (!tours.length) tours = (await get<{ tours: TourRow[] }>('/api/admin/tours')).tours
      const d = await get<Pilot>('/api/admin/pilot', tourId ? { tour_id: tourId } : undefined)
      tourId = d.tour.id
      paint(d)
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  const bars = (counts: Record<string, number>, label: (k: string) => string): HTMLElement => {
    const max = Math.max(1, ...Object.values(counts))
    return h('ul', { class: 'adm-bars' }, Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, n]) =>
      h('li', null, h('span', { class: 'adm-bars__l' }, label(k)),
        h('span', { class: 'adm-bars__bar' }, h('span', { style: `width:${(n / max) * 100}%` })),
        h('span', { class: 'num' }, String(n)))))
  }

  function paint(d: Pilot): void {
    const locale = getLocale()
    const median = d.activation.median_hours_to_first_session
    const parts: (HTMLElement | null)[] = [
      select(t('admin.pilot.tour'), tours.map(r => ({ value: r.id, label: tourName(r, locale) })), tourId, v => { tourId = v; void load() }),
      h('div', { class: 'grid-2 adm-stats' },
        statCard({ icon: 'users', label: t('admin.pilot.families'), value: String(d.families) }),
        statCard({ icon: 'flame', label: t('admin.pilot.activation'), value: pct(d.activation.share), hint: t('admin.pilot.activation_hint', { n: d.activation.with_session, hours: median === null ? '–' : formatNumber(median, 0) }) }),
        statCard({ icon: 'smartphone', label: t('admin.pilot.child_devices'), value: pct(d.child_devices.share), hint: t('admin.pilot.child_devices_hint', { paired: d.child_devices.families_with_paired_device, total: d.child_devices.families_with_child_account }) }),
        statCard({ icon: 'sparkles', label: t('admin.pilot.push'), value: pct(d.push.share), hint: t('admin.pilot.push_hint', { n: d.push.families_with_push }) })),
      // Desktop: invitations and the charts | bug reports and the latest answers (ADR-022).
      h('div', { class: 'split' }, h('div', { class: 'stack stack--lg' }, ...[
      card({ icon: 'messageCircle', title: t('admin.pilot.invitations'), level: 2 },
        h('div', { class: 'row row--wrap' }, (['pending', 'sent', 'used', 'expired'] as const).map(s =>
          h('span', { class: 'chip chip--muted' }, `${t(`admin.invitation_status.${s}`)}: ${d.invitations[s]}`))),
        button({ label: t('admin.pilot.open_invites'), href: '/admin/invitationer', variant: 'secondary', size: 'sm' })),
      Object.keys(d.feedback.weekly_choices).length ? card({ title: t('admin.pilot.weekly'), level: 2 }, bars(d.feedback.weekly_choices, k => tOr(`feedback.choice.${k}`, k))) : null,
      Object.keys(d.feedback.fun).length ? card({ title: t('admin.pilot.fun'), level: 2 }, bars(d.feedback.fun, k => tOr(`log.fun.${k}`, k))) : null,
      ].filter((x): x is HTMLElement => x !== null)), h('div', { class: 'stack stack--lg' },
      card({ icon: 'bug', title: t('admin.pilot.bugs', { n: d.bug_reports.count }), level: 2 },
        d.bug_reports.latest.length ? h('ul', { class: 'adm-notes' }, d.bug_reports.latest.map(b => h('li', null,
          h('p', null, b.free_text),
          h('p', { class: 'caption' }, formatDate(b.created_at, 'medium'))))) : h('p', { class: 'muted' }, t('admin.pilot.none'))),
      card({ icon: 'messageCircle', title: t('admin.pilot.latest'), level: 2 },
        d.feedback.latest.length ? h('ul', { class: 'adm-notes' }, d.feedback.latest.map(f => h('li', null,
          h('p', null, h('span', { class: 'chip' }, t(`admin.pilot.kind.${f.kind}`, {}) ), ' ',
            f.choice ? tOr(`feedback.choice.${f.choice}`, f.choice) : f.scores ? Object.entries(f.scores).map(([k, v]) => `${k} ${v}`).join(' · ') : ''),
          f.free_text ? h('p', null, f.free_text) : null,
          h('p', { class: 'caption' }, formatDate(f.created_at, 'medium'))))) : h('p', { class: 'muted' }, t('admin.pilot.none'))))),
      button({ label: t('admin.pilot.csv'), href: `/api/admin/feedback.csv?tour_id=${encodeURIComponent(tourId)}`, icon: 'download', variant: 'secondary', block: true, class: 'adm-csv' })]
    view.replaceChildren(...parts.filter((x): x is HTMLElement => x !== null))
    view.querySelector('.adm-csv')?.setAttribute('download', 'feedback.csv')
  }

  void load()
}
