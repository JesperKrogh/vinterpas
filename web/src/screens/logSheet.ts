// "Log pas" (spec 4.4 + 4.13): a bottom sheet from Home. With the defaults (the suggested pas,
// today, everyone who was there) it is two taps from Home: "Log pas", then "Gem pas".
// Saving goes through the offline outbox (offline/sync.ts), so it also works in a cellar gym.

import './log.css'
import { ApiError } from '../api'
import { formatDate, t, tOr } from '../i18n'
import { addDays, today as appToday } from '../clock'
import { h, icon } from '../dom'
import { newId, saveSession, type SaveOutcome, type SessionPayload } from '../offline/sync'
import { avatar, avatarToggle } from '../ui/avatar'
import { button, withLoading } from '../ui/button'
import { notice } from '../ui/card'
import { openSheet } from '../ui/sheet'
import type { HomeData } from './homeShared'
import type { PasContent } from './pasContent'

type Kind = SessionPayload['kind']

/** Ven Rundt: the long pas is shown from the third measuring week ("uge 53 + 1", spec 1c). */
const LONG_FROM_WEEK: Record<string, number> = { 'ven-rundt': 3 }
const MAX_DAYS_BACK = 7 // R1

export interface LogSheetOptions {
  home: HomeData
  /** The pas that is selected when the sheet opens: A to begin the week, then B. */
  suggested: 'A' | 'B'
  /** Pas times from content/pas.json; when missing, the buttons just leave the time out. */
  content?: PasContent | null
  onSaved: (outcome: SaveOutcome, payload: SessionPayload) => void
}

/** "6–10 min", "3 min" ... from content/pas.json's `minutes` (a number or {short,normal} / {min,max}); null if unknown. */
export function kindTime(c: PasContent | null | undefined, k: Kind): string | null {
  const m = (c?.types as Record<string, { minutes?: unknown }> | undefined)?.[k]?.minutes
  if (typeof m === 'number') return t('log.time.single', { n: m })
  if (m && typeof m === 'object') {
    const r = m as { short?: number; normal?: number; min?: number; max?: number }
    const a = r.short ?? r.min
    const b = r.normal ?? r.max
    if (a !== undefined && b !== undefined) return t('log.time.range', { a, b })
  }
  return null
}

interface Person { id: string; nickname: string; avatar_key: string; active: boolean }

export function openLogSheet(o: LogSheetOptions): void {
  const { home } = o
  const isChild = home.viewer.kind === 'child' || home.viewer.kind === 'youth'
  const features = home.tour?.features ?? {}

  // Who can be marked as taking part. A child or young person is always in (R2b).
  const everyone: Person[] = [
    ...home.sailors.map(s => ({ id: s.participant_id, nickname: s.nickname, avatar_key: s.avatar_key, active: s.status === 'active' })),
    ...home.others.map(p => ({ id: p.participant_id, nickname: p.nickname, avatar_key: p.avatar_key, active: true })),
  ]
  const me = isChild ? everyone.find(p => p.id === home.viewer.participant_id) ?? null : null
  const others = everyone.filter(p => p.id !== me?.id)
  const chosen = new Set<string>(isChild ? (me ? [me.id] : []) : everyone.filter(p => p.active).map(p => p.id))

  let kind: Kind = o.suggested
  let longBase: 'A' | 'B' = o.suggested
  let performedOn = appToday()
  let fun: 1 | 2 | 3 | null = null
  const id = newId() // one id per sheet: a second tap on Gem can never log a second pas

  const showLong = !home.tour || !home.week || home.week.seq >= (LONG_FROM_WEEK[home.tour.key] ?? 1)

  // ── Pas type ─────────────────────────────────────────────────────────
  const typeButtons = new Map<Kind, HTMLButtonElement>()
  const typeBtn = (k: Kind, quiet: boolean): HTMLButtonElement => {
    const b = h('button', {
      class: ['choice', quiet ? 'choice--quiet' : 'choice--big'], type: 'button', role: 'radio', 'aria-checked': String(k === kind),
      dataset: { kind: k },
      onClick: () => { kind = k; syncType() },
    }, h('span', { class: 'choice__title' }, t(`log.kind.${k}.title`)),
      kindTime(o.content, k) ? h('span', { class: 'choice__time' }, icon('clock'), kindTime(o.content, k)) : null,
      h('span', { class: 'choice__sub' }, t(`log.kind.${k}.sub`)))
    typeButtons.set(k, b)
    return b
  }
  const baseRow = h('div', { class: 'log__base', hidden: true },
    h('span', { class: 'field__label', id: 'log-base-label' }, t('log.long.base')),
    h('div', { class: 'segmented', role: 'group', 'aria-labelledby': 'log-base-label' },
      (['A', 'B'] as const).map(b => h('button', {
        type: 'button', 'aria-pressed': String(b === longBase), dataset: { base: b },
        onClick: () => { longBase = b; syncType() },
      }, t(`log.long.base_${b}`)))),
    h('p', { class: 'small muted' }, t('log.long.counts')))
  function syncType(): void {
    for (const [k, b] of typeButtons) b.setAttribute('aria-checked', String(k === kind))
    baseRow.hidden = kind !== 'long'
    baseRow.querySelectorAll<HTMLButtonElement>('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.base === longBase)))
  }
  const types = h('section', { class: 'log__section' },
    h('h3', { class: 'log__label', id: 'log-kind-label' }, t('log.kind.label')),
    h('div', { class: 'log__types', role: 'radiogroup', 'aria-labelledby': 'log-kind-label' },
      h('div', { class: 'log__types-main' }, typeBtn('A', false), typeBtn('B', false)),
      h('div', { class: ['log__types-more', showLong ? '' : 'log__types-more--two'] },
        showLong ? typeBtn('long', true) : null, typeBtn('micro', true), typeBtn('bonus', true))),
    baseRow)

  // ── Who was there ────────────────────────────────────────────────────
  const gem = button({ label: t('log.save'), variant: 'primary', size: 'lg', block: true, icon: 'check', onClick: () => void save() })
  gem.dataset.testid = 'log-save'
  const syncSave = () => { (gem as HTMLButtonElement).disabled = chosen.size === 0 }
  const toggle = (p: Person) => avatarToggle({
    key: p.avatar_key, name: p.nickname, pressed: chosen.has(p.id),
    onChange: on => { if (on) chosen.add(p.id); else chosen.delete(p.id); syncSave(); needHint.hidden = chosen.size > 0 },
  })
  const needHint = h('p', { class: 'small muted', hidden: true }, t('log.who.none'))
  const who = (isChild
    ? h('section', { class: 'log__section' },
        h('h3', { class: 'log__label' }, t('log.who.child_label')),
        me ? h('div', { class: 'log__me' }, avatar(me.avatar_key, { size: 'md' }), h('strong', null, t('log.who.you', { name: me.nickname })), h('span', { class: 'log__me-check', 'aria-hidden': 'true' }, icon('check'))) : null,
        others.length ? [h('h3', { class: 'log__label log__label--sub' }, t('log.who.anyone')), h('div', { class: 'log__people' }, others.map(toggle))] : null)
    : h('section', { class: 'log__section' },
        h('h3', { class: 'log__label' }, t('log.who.label')),
        others.length + home.sailors.length > 1 ? h('p', { class: 'small muted' }, t('log.who.hint')) : null,
        h('div', { class: 'log__people' }, everyone.map(toggle)),
        needHint))

  // ── Date ─────────────────────────────────────────────────────────────
  const todayIso = appToday()
  // R1: 7 days back, never before the tour; while today <= backfill_until, back to the tour start.
  const backfill = !!home.tour?.backfill_until && todayIso <= home.tour.backfill_until
  const earliest = home.tour
    ? (backfill ? home.tour.start_date : maxDate(home.tour.start_date, addDays(todayIso, -MAX_DAYS_BACK)))
    : addDays(todayIso, -MAX_DAYS_BACK)
  const days: string[] = []
  for (let d = todayIso; d >= earliest; d = addDays(d, -1)) days.push(d)
  const dateButtons = days.map((d, i) => h('button', {
    class: 'date-chip', type: 'button', role: 'radio', 'aria-checked': String(d === performedOn), dataset: { date: d },
    onClick: () => { performedOn = d; dateButtons.forEach(b => b.setAttribute('aria-checked', String(b.dataset.date === d))) },
  }, i === 0 ? t('common.today') : i === 1 ? t('common.yesterday') : formatDate(d, 'weekday')))
  const date = days.length > 1
    ? h('section', { class: 'log__section' },
        h('h3', { class: 'log__label', id: 'log-date-label' }, t('log.date.label')),
        h('div', { class: 'date-chips', role: 'radiogroup', 'aria-labelledby': 'log-date-label' }, dateButtons))
    : null

  // ── Optional smileys (when the pilot's one-tap question after saving is off) ───
  const smileys = features.feedback ? null : h('section', { class: 'log__section' },
    h('h3', { class: 'log__label', id: 'log-fun-label' }, t('log.fun.label')),
    h('div', { class: 'fun-row', role: 'radiogroup', 'aria-labelledby': 'log-fun-label' },
      ([3, 2, 1] as const).map(v => h('button', {
        class: 'fun-btn', type: 'button', role: 'radio', 'aria-checked': 'false', 'aria-label': t(`log.fun.${v}`), dataset: { fun: String(v) },
        onClick: (ev: Event) => {
          fun = fun === v ? null : v
          ;(ev.currentTarget as HTMLElement).parentElement!.querySelectorAll('button').forEach(b => b.setAttribute('aria-checked', String(Number((b as HTMLElement).dataset.fun) === fun)))
        },
      }, FUN_EMOJI[v]))))

  const errorBox = h('div', { class: 'log__error', hidden: true, role: 'alert' })

  syncType()
  syncSave()

  const sheet = openSheet({
    title: t(isChild ? 'home.log.title_child' : 'home.log.title'),
    initialFocus: '[data-testid="log-save"]',
    content: h('div', { class: 'log stack stack--lg' }, types, who, date, smileys, errorBox),
    footer: gem,
  })

  async function save(): Promise<void> {
    if (chosen.size === 0) return
    const payload: SessionPayload = {
      id, performed_on: performedOn, kind, participant_ids: [...chosen],
      ...(kind === 'long' ? { long_base: longBase } : {}),
      ...(fun ? { fun } : {}),
    }
    errorBox.hidden = true
    try {
      const outcome = await withLoading(gem, () => saveSession(payload))
      sheet.close()
      o.onSaved(outcome, payload)
    } catch (err) {
      const key = err instanceof ApiError ? err.messageKey : 'common.error.generic'
      errorBox.replaceChildren(notice(tOr(key, t('common.error.generic')), { icon: 'info' }))
      errorBox.hidden = false
    }
  }
}

export const FUN_EMOJI = { 3: '😃', 2: '🙂', 1: '😕' } as const

function maxDate(a: string, b: string): string {
  return a > b ? a : b
}
