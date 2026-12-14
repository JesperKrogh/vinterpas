// Tours (spec 1): dates, flags and rules, the measuring weeks (rule T2),
// ports with their nautical miles, crews and the text of each week.

import './more.css'
import { del, get, patch, post, put } from '../api'
import { h, uniqueId } from '../dom'
import { formatDateRange, formatNumber, getLocale, t } from '../i18n'
import { button, withLoading } from '../ui/button'
import { card, notice } from '../ui/card'
import { openSheet } from '../ui/sheet'
import { errorState, skeleton } from '../ui/states'
import { toast } from '../ui/toast'
import { confirmSheet } from './confirm'
import { errText, select, tourName, type TourRow } from './adminShared'

interface TourFull {
  id: string; key: string; name_da: string; name_en: string; start_date: string; end_date: string
  is_pilot: boolean; invite_only: boolean; features: Record<string, boolean>
  crew_competition_from_week: number | null; joker_policy: 'per_tour' | 'per_month'
  participation_target: number; route_total_nm: number; min_crew_sailors: number; backfill_until: string | null
}
interface Week { seq: number; first_day: string; last_day: string; label_da: string; label_en: string }
interface Port { id: string; seq: number; name_da: string; name_en: string; cumulative_nm: number; x: number; y: number }
interface Crew { id: string; key: string; name_da: string; name_en: string; color: string; family_count: number; sailor_count: number }
interface WeekText { week_seq: number; text_da: string; text_en: string }
interface Detail { tour: TourFull; weeks: Week[]; ports: Port[]; crews: Crew[]; week_texts: WeekText[]; has_closed_weeks: boolean }

const FEATURES = ['crews', 'feedback', 'picture_code'] as const

/** A labelled input; read the value with .get(). */
function field(label: string, value: string | number | null, o: { type?: string; step?: string; hint?: string; max?: number } = {}): { el: HTMLElement; get: () => string } {
  const id = uniqueId('af')
  const input = h('input', { class: 'input', id, type: o.type ?? 'text', value: value === null ? '' : String(value), step: o.step, maxlength: o.max ? String(o.max) : undefined }) as HTMLInputElement
  return { el: h('div', { class: 'field' }, h('label', { class: 'field__label', for: id }, label), o.hint ? h('span', { class: 'field__hint' }, o.hint) : null, input), get: () => input.value.trim() }
}

function toggle(label: string, on: boolean): { el: HTMLElement; get: () => boolean } {
  const id = uniqueId('at')
  const box = h('input', { type: 'checkbox', id, checked: on }) as HTMLInputElement
  return { el: h('label', { class: 'check', for: id }, box, h('span', null, label)), get: () => box.checked }
}

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)
  let tours: TourRow[] = []
  let tourId = ''

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([60, 300, 200]))
    try {
      if (!tours.length || !tourId) {
        tours = (await get<{ tours: TourRow[] }>('/api/admin/tours')).tours
        tourId = tourId || (tours.find(x => x.is_pilot) ?? tours[0])?.id || ''
      }
      const d = tourId ? await get<Detail>(`/api/admin/tours/${tourId}`) : null
      paint(d)
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  /** Run a save: spinner, a calm toast on success, the API's message on failure. */
  const run = (btn: HTMLElement, work: () => Promise<unknown>, reload = true) => withLoading(btn, async () => {
    try { await work(); toast(t('admin.tour.saved'), { tone: 'success', duration: 1800 }); if (reload) await load() } catch (err) { toast(errText(err)) }
  })

  function paint(d: Detail | null): void {
    const locale = getLocale()
    const parts: (HTMLElement | null)[] = [
      h('div', { class: 'row' },
        h('div', { style: 'flex:1;min-width:0' }, select(t('admin.tour.pick'), tours.map(r => ({ value: r.id, label: tourName(r, locale) })), tourId, v => { tourId = v; void load() })),
        button({ label: t('admin.tour.new'), icon: 'plus', size: 'sm', variant: 'secondary', onClick: newTour })),
    ]
    // Two columns on desktop (rules | weeks, ports, crews); one stack on a phone, same order.
    if (d) parts.push(h('div', { class: 'split' },
      h('div', { class: 'stack stack--lg' }, settingsCard(d)),
      h('div', { class: 'stack stack--lg' }, weeksCard(d), portsCard(d), crewsCard(d))), textsCard(d))
    view.replaceChildren(...parts.filter((p): p is HTMLElement => p !== null))
  }

  // ── Dates, rules and flags ─────────────────────────────────────────────
  function settingsCard(d: Detail): HTMLElement {
    const x = d.tour
    const nameDa = field(t('admin.tour.name_da'), x.name_da), nameEn = field(t('admin.tour.name_en'), x.name_en)
    const start = field(t('admin.tour.start'), x.start_date, { type: 'date' }), end = field(t('admin.tour.end'), x.end_date, { type: 'date' })
    const total = field(t('admin.tour.route_total'), x.route_total_nm, { type: 'number', step: '0.1' })
    const backfill = field(t('admin.tour.backfill'), x.backfill_until, { type: 'date' })
    const minCrew = field(t('admin.tour.min_crew'), x.min_crew_sailors, { type: 'number' })
    const target = field(t('admin.tour.target'), x.participation_target, { type: 'number', step: '0.01', hint: t('admin.tour.target_hint') })
    const crewFrom = field(t('admin.tour.crew_from'), x.crew_competition_from_week, { type: 'number', hint: t('admin.tour.crew_from_hint') })
    let joker = x.joker_policy
    const pilot = toggle(t('admin.tour.is_pilot'), x.is_pilot), invite = toggle(t('admin.tour.invite_only'), x.invite_only)
    const feats = FEATURES.map(f => [f, toggle(t(`admin.tour.feature.${f}`), Boolean(x.features[f]))] as const)
    const save = button({ label: t('common.action.save'), block: true, onClick: () => { void run(save, () => patch(`/api/admin/tours/${x.id}`, {
      name_da: nameDa.get(), name_en: nameEn.get(), start_date: start.get(), end_date: end.get(), route_total_nm: Number(total.get()),
      backfill_until: backfill.get() || null, min_crew_sailors: Number(minCrew.get()), participation_target: Number(target.get()),
      crew_competition_from_week: crewFrom.get() ? Number(crewFrom.get()) : null, joker_policy: joker,
      is_pilot: pilot.get(), invite_only: invite.get(), features: Object.fromEntries(feats.map(([k, f]) => [k, f.get()])),
    })) } })
    return card({ icon: 'calendar', title: t('admin.tour.settings'), level: 2 },
      h('p', { class: 'caption' }, `${t('admin.tour.key')}: ${x.key}`),
      nameDa.el, nameEn.el,
      h('div', { class: 'grid-2' }, start.el, end.el),
      d.has_closed_weeks ? notice(t('admin.tour.dates_locked'), { icon: 'info' }) : null,
      total.el, backfill.el,
      select(t('admin.tour.joker'), [{ value: 'per_tour', label: t('admin.tour.joker_per_tour') }, { value: 'per_month', label: t('admin.tour.joker_per_month') }], joker, v => { joker = v as typeof joker }),
      h('div', { class: 'grid-2' }, minCrew.el, target.el), crewFrom.el,
      h('div', { class: 'stack stack--sm' }, h('h3', null, t('admin.tour.flags')), pilot.el, invite.el, feats.map(([, f]) => f.el)),
      save)
  }

  function newTour(): void {
    const key = field(t('admin.tour.key'), '', { hint: t('admin.tour.key_hint') })
    const nameDa = field(t('admin.tour.name_da'), ''), nameEn = field(t('admin.tour.name_en'), '')
    const start = field(t('admin.tour.start'), '', { type: 'date' }), end = field(t('admin.tour.end'), '', { type: 'date' })
    const total = field(t('admin.tour.route_total'), '', { type: 'number', step: '0.1' })
    const err = h('p', { class: 'fb-error', role: 'alert' })
    const go = button({ label: t('admin.tour.create'), block: true, onClick: () => { void withLoading(go, async () => {
      try {
        const r = await post<{ tour: { id: string } }>('/api/admin/tours', { key: key.get(), name_da: nameDa.get(), name_en: nameEn.get(), start_date: start.get(), end_date: end.get(), route_total_nm: Number(total.get()), joker_policy: 'per_tour' })
        sheet.close(); tourId = r.tour.id; tours = []; await load()
      } catch (e) { err.textContent = errText(e) }
    }) } })
    const sheet = openSheet({ title: t('admin.tour.new'), content: h('div', { class: 'stack' }, key.el, nameDa.el, nameEn.el, h('div', { class: 'grid-2' }, start.el, end.el), total.el, err, go) })
  }

  // ── Weeks ──────────────────────────────────────────────────────────────
  function weeksCard(d: Detail): HTMLElement {
    const regen = button({ label: t('admin.tour.regenerate'), variant: 'secondary', size: 'sm', disabled: d.has_closed_weeks, onClick: () => { void run(regen, () => post(`/api/admin/tours/${d.tour.id}/weeks/regenerate`, {})) } })
    return card({ icon: 'clock', title: t('admin.tour.weeks', { n: d.weeks.length }), level: 2 },
      h('ol', { class: 'adm-rows' }, d.weeks.map(w => h('li', null,
        h('span', { class: 'num' }, String(w.seq)), h('span', null, locale() === 'en' ? w.label_en : w.label_da), h('span', { class: 'caption' }, formatDateRange(w.first_day, w.last_day))))),
      regen)
  }
  const locale = getLocale

  // ── Ports ──────────────────────────────────────────────────────────────
  function portForm(d: Detail, p: Port | null): void {
    const seq = field(t('admin.tour.port.seq'), p?.seq ?? d.ports.length + 1, { type: 'number' })
    const da = field(t('admin.tour.name_da'), p?.name_da ?? ''), en = field(t('admin.tour.name_en'), p?.name_en ?? '')
    const nm = field(t('admin.tour.port.nm'), p?.cumulative_nm ?? '', { type: 'number', step: '0.1', hint: t('admin.tour.port.nm_hint', { total: formatNumber(d.tour.route_total_nm) }) })
    const x = field('x', p?.x ?? '', { type: 'number', step: '0.1', hint: t('admin.tour.port.xy_hint') }), y = field('y', p?.y ?? '', { type: 'number', step: '0.1' })
    const err = h('p', { class: 'fb-error', role: 'alert' })
    const body = () => ({ seq: Number(seq.get()), name_da: da.get(), name_en: en.get(), cumulative_nm: Number(nm.get()), x: Number(x.get()), y: Number(y.get()) })
    const go = button({ label: t('common.action.save'), block: true, onClick: () => { void withLoading(go, async () => {
      try {
        if (p) await patch(`/api/admin/tours/${d.tour.id}/ports/${p.id}`, body()); else await post(`/api/admin/tours/${d.tour.id}/ports`, body())
        sheet.close(); await load()
      } catch (e) { err.textContent = errText(e) }
    }) } })
    const sheet = openSheet({ title: p ? p.name_da : t('admin.tour.port.add'), content: h('div', { class: 'stack' }, seq.el, da.el, en.el, nm.el, h('div', { class: 'grid-2' }, x.el, y.el), err, go) })
  }

  function portsCard(d: Detail): HTMLElement {
    return card({ icon: 'map', title: t('admin.tour.ports'), level: 2, text: t('admin.tour.ports_text') },
      d.ports.length ? h('ol', { class: 'adm-rows' }, d.ports.map(p => h('li', null,
        h('span', { class: 'num' }, String(p.seq)),
        h('span', null, locale() === 'en' ? p.name_en : p.name_da),
        h('span', { class: 'caption' }, t('admin.tour.port.nm_short', { nm: formatNumber(p.cumulative_nm) })),
        h('span', { class: 'row' },
          button({ label: t('common.action.edit'), size: 'sm', variant: 'ghost', onClick: () => portForm(d, p) }),
          button({ label: t('common.action.delete'), size: 'sm', variant: 'ghost', class: 'btn--danger-text', onClick: () => confirmSheet({
            title: t('common.action.delete'), text: t('admin.tour.port.delete_text', { name: p.name_da }), confirmLabel: t('common.action.delete'),
            onConfirm: async () => { await del(`/api/admin/tours/${d.tour.id}/ports/${p.id}`); await load() } }) })))))
        : h('p', { class: 'muted' }, t('admin.tour.no_ports')),
      button({ label: t('admin.tour.port.add'), icon: 'plus', variant: 'secondary', onClick: () => portForm(d, null) }))
  }

  // ── Crews ──────────────────────────────────────────────────────────────
  function crewForm(d: Detail, c: Crew | null): void {
    const key = field(t('admin.tour.key'), c?.key ?? '', { hint: t('admin.tour.key_hint') })
    const da = field(t('admin.tour.name_da'), c?.name_da ?? ''), en = field(t('admin.tour.name_en'), c?.name_en ?? '')
    const color = field(t('admin.tour.crew.color'), c?.color ?? '#1a56db', { type: 'color' })
    const err = h('p', { class: 'fb-error', role: 'alert' })
    const go = button({ label: t('common.action.save'), block: true, onClick: () => { void withLoading(go, async () => {
      try {
        const body = { key: key.get(), name_da: da.get(), name_en: en.get(), color: color.get() }
        if (c) await patch(`/api/admin/tours/${d.tour.id}/crews/${c.id}`, { name_da: body.name_da, name_en: body.name_en, color: body.color })
        else await post(`/api/admin/tours/${d.tour.id}/crews`, body)
        sheet.close(); await load()
      } catch (e) { err.textContent = errText(e) }
    }) } })
    const sheet = openSheet({ title: c ? c.name_da : t('admin.tour.crew.add'), content: h('div', { class: 'stack' }, c ? null : key.el, da.el, en.el, color.el, err, go) })
  }

  function crewsCard(d: Detail): HTMLElement {
    const assign = button({ label: t('admin.tour.crew.assign'), variant: 'secondary', onClick: () => { void run(assign, () => post(`/api/admin/tours/${d.tour.id}/crews/assign`, {})) } })
    return card({ icon: 'users', title: t('admin.tour.crews'), level: 2 },
      d.crews.length ? h('ul', { class: 'adm-rows' }, d.crews.map(c => h('li', null,
        h('span', { class: 'adm-swatch', style: `background:${c.color}`, 'aria-hidden': 'true' }),
        h('span', null, locale() === 'en' ? c.name_en : c.name_da),
        h('span', { class: 'caption' }, t('admin.tour.crew.counts', { families: c.family_count, sailors: c.sailor_count })),
        h('span', { class: 'row' },
          button({ label: t('common.action.edit'), size: 'sm', variant: 'ghost', onClick: () => crewForm(d, c) }),
          button({ label: t('common.action.delete'), size: 'sm', variant: 'ghost', class: 'btn--danger-text', onClick: () => confirmSheet({
            title: t('common.action.delete'), text: t('admin.tour.crew.delete_text', { name: c.name_da }), confirmLabel: t('common.action.delete'),
            onConfirm: async () => { await del(`/api/admin/tours/${d.tour.id}/crews/${c.id}`); await load() } }) })))))
        : h('p', { class: 'muted' }, t('admin.tour.no_crews')),
      h('div', { class: 'row row--wrap' }, button({ label: t('admin.tour.crew.add'), icon: 'plus', variant: 'secondary', onClick: () => crewForm(d, null) }), d.crews.length ? assign : null))
  }

  // ── Week texts ─────────────────────────────────────────────────────────
  function textsCard(d: Detail): HTMLElement {
    const byWeek = new Map(d.week_texts.map(x => [x.week_seq, x]))
    return card({ icon: 'flag', title: t('admin.tour.texts'), level: 2, text: t('admin.tour.texts_text') },
      d.weeks.map(w => {
        const cur = byWeek.get(w.seq)
        const da = field(t('admin.tour.text_da'), cur?.text_da ?? '', { max: 200 }), en = field(t('admin.tour.text_en'), cur?.text_en ?? '', { max: 200 })
        const save = button({ label: t('common.action.save'), size: 'sm', variant: 'secondary', onClick: () => { void run(save, () => put(`/api/admin/tours/${d.tour.id}/week-texts/${w.seq}`, { text_da: da.get(), text_en: en.get() }), false) } })
        return h('div', { class: 'adm-text stack stack--sm' }, h('h3', null, `${locale() === 'en' ? w.label_en : w.label_da} · ${formatDateRange(w.first_day, w.last_day)}`), da.el, en.el, save)
      }))
  }

  void load()
}
