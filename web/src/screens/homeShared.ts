// Everything Home ("Denne uge") and the child's Home ("Min uge") have in common:
// loading /api/home (with an offline copy), the sections, and the Log pas flow.
// home.ts and homeChild.ts only pick the variant.

import './home.css'
import { ApiError, del, get } from '../api'
import { h, icon, raw } from '../dom'
import { formatDate, formatDateRange, formatNumber, getLocale, intlLocale, t } from '../i18n'
import { getMe } from '../state'
import { avatar } from '../ui/avatar'
import { buoy, buoyPair } from '../ui/buoy'
import { button } from '../ui/button'
import { card, notice, progressBar, statCard } from '../ui/card'
import { emptyState, errorState, skeleton } from '../ui/states'
import { toast } from '../ui/toast'
import { confirmSheet } from './confirm'
import { SYNCED_EVENT, pendingCount } from '../offline/sync'
import { openLogSheet } from './logSheet'
import { celebrateSaved } from './celebrate'
import { syncAppBadge } from '../appBadge'
import { isIos, isStandalone } from '../offline/pwa'

// ── Payload (contract 5.1) ─────────────────────────────────────────────────

export interface HomeSailor {
  participant_id: string
  nickname: string
  avatar_key: string
  status: string
  sessions: number
  goal: number
  joint_sessions: number
  goal_met: boolean
  pause_week: boolean
  streak: number
  longest_streak: number
  weeks_total: number
  tours_total: number
  /** null outside a tour (harbour stay, before/after): the joker only exists within a tour. */
  joker: { available: boolean; used_this_week: boolean; policy: string; month: number | null; label_key: string } | null
  streak_note_key: string | null
  is_viewer: boolean
}

export interface HomeOther {
  participant_id: string
  nickname: string
  avatar_key: string
  kind: string
  trained_this_week: boolean
}

export interface CrewRow { crew_id: string; key: string; name: string; color?: string; score_pct: number | null; too_few: boolean; is_own: boolean }

export interface HomeData {
  mode: 'tour' | 'harbour_stay' | 'before_first_tour' | 'after_last_tour'
  tour: { id: string; key: string; name: string; start_date: string; end_date: string; backfill_until?: string | null; features: Record<string, boolean> } | null
  next_tour: { name: string; start_date: string } | null
  week: { seq: number; label: string; first_day: string; last_day: string; days_left: number } | null
  viewer: { participant_id: string; kind: 'guardian' | 'child' | 'youth' }
  sailors: HomeSailor[]
  others: HomeOther[]
  family: { joint_weeks_total: number; joint_this_week: boolean }
  chart: { nm_total: number; route_total_nm: number; next_port: { name: string; nm_to: number } | null; family_nm: number | null; extra_lap: { nm: number } | null } | null
  crew: { own: unknown; crews: CrewRow[] } | null
  week_text: string | null
  badges_unseen: { key: string; participant_id: string | null }[]
  prompts: { weekly_due: boolean; final_due: boolean }
  notices: { key: string; participant_id?: string; nickname?: string }[]
}

/** One row of GET /api/sessions (contract 10). */
export interface WeekSession {
  id: string
  performed_on: string
  kind: 'A' | 'B' | 'long' | 'micro' | 'bonus'
  is_joint: boolean
  participants: { id: string; nickname: string; avatar_key: string }[]
  logged_by: { id: string; nickname: string } | null
  can_undo: boolean
}

const CACHE_KEY = 'vp_home'

/** The sessions of the current week; null when offline or outside a tour (the card is then left out). */
async function loadWeekSessions(home: HomeData): Promise<WeekSession[] | null> {
  if (home.mode !== 'tour' || !home.week) return null
  try {
    const res = await get<{ sessions: WeekSession[] }>('/api/sessions', { week_seq: home.week.seq })
    return res.sessions
  } catch {
    return null
  }
}

/** Fetch Home in the language on screen. Offline: the last copy from this device, marked `stale`. */
export async function loadHome(): Promise<{ home: HomeData; stale: boolean }> {
  try {
    const home = await get<HomeData>('/api/home', { locale: getLocale() })
    try { localStorage.setItem(CACHE_KEY, JSON.stringify(home)) } catch { /* storage full */ }
    return { home, stale: false }
  } catch (err) {
    if (err instanceof ApiError && err.isNetwork) {
      try {
        const cached = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null') as HomeData | null
        if (cached) return { home: cached, stale: true }
      } catch { /* fall through */ }
    }
    throw err
  }
}

// ── The screen ─────────────────────────────────────────────────────────────

export type Variant = 'parent' | 'child'

/**
 * Render Home into `root`. Returns a cleanup. The screen rebuilds itself after a
 * saved session, when queued sessions get synced and when the app comes back online.
 */
export function mountHome(root: HTMLElement, variant: Variant): () => void {
  let selected: string | null = null
  let alive = true
  let seq = 0
  let data: { home: HomeData; stale: boolean; pending: number; sessions: WeekSession[] | null } | null = null

  const view = h('div', { class: 'home stack stack--lg' })
  root.append(view)
  view.append(skeleton([120, 220, 64, 96]))

  function paint(): void {
    if (!data) return
    const { home, stale, pending, sessions } = data
    if (!selected || !home.sailors.some(s => s.participant_id === selected)) {
      selected = (home.sailors.find(s => s.is_viewer) ?? home.sailors[0])?.participant_id ?? null
    }
    view.replaceChildren(...build(home, { variant, stale, pending, sessions, selected, select: id => { selected = id; paint() }, afterSave: refresh }))
  }

  async function refresh(): Promise<void> {
    const mine = ++seq
    try {
      const { home, stale } = await loadHome()
      const pending = await pendingCount()
      const sessions = stale ? null : await loadWeekSessions(home)
      if (!alive || mine !== seq) return
      if (!stale) syncAppBadge(home.sailors)
      data = { home, stale, pending, sessions }
      paint()
    } catch (err) {
      if (!alive || mine !== seq) return
      view.replaceChildren(errorState(err, () => void refresh()))
    }
  }

  const reload = () => void refresh()
  window.addEventListener(SYNCED_EVENT, reload)
  window.addEventListener('online', reload)
  void refresh()

  return () => {
    alive = false
    window.removeEventListener(SYNCED_EVENT, reload)
    window.removeEventListener('online', reload)
  }
}

interface BuildOpts {
  variant: Variant
  stale: boolean
  pending: number
  sessions: WeekSession[] | null
  selected: string | null
  select: (id: string) => void
  afterSave: () => Promise<void>
}

function build(home: HomeData, o: BuildOpts): HTMLElement[] {
  const out: (HTMLElement | null)[] = []
  const child = o.variant === 'child'
  const sailor = home.sailors.find(s => s.participant_id === o.selected) ?? home.sailors[0] ?? null
  const inTour = home.mode === 'tour' && home.week !== null

  out.push(statusNotices(home, o))
  out.push(inTour ? weekHeader(home, sailor, child) : harbourCard(home))
  if (inTour && !child) out.push(sailorRow(home, sailor, o.select))

  if (sailor) {
    if (inTour) out.push(bigBuoys(home, sailor, child))
    if (inTour) out.push(logButton(home, o))
    out.push(statRow(sailor))
    const note = streakNote(sailor)
    if (note) out.push(h('p', { class: 'home__streak-note small muted center' }, note))
  } else {
    out.push(emptyState({
      art: 'calm',
      title: t('home.no_sailors.title'),
      text: t('home.no_sailors.text'),
      action: button({ label: t('home.no_sailors.cta'), href: '/familie', icon: 'plus' }),
    }))
  }
  if (child) out.push(familyDots(home))
  if (inTour) out.push(weekSessions(o))
  out.push(chartCard(home))
  out.push(crewBar(home))
  if (home.week_text && inTour) out.push(h('p', { class: 'home__week-text' }, icon('sparkles'), h('span', null, home.week_text)))
  out.push(promptCards(home))
  return out.filter((x): x is HTMLElement => x !== null)
}

/** "december" / "December" for month 1-12. */
function monthName(m: number): string {
  return new Intl.DateTimeFormat(intlLocale(), { timeZone: 'UTC', month: 'long' }).format(new Date(Date.UTC(2024, m - 1, 1)))
}

// ── Sections ───────────────────────────────────────────────────────────────

/** Spec 4.2: a parent or youth on iOS in Safari is nudged to the install guide until it is done (or the app runs installed). */
function needsIosInstall(): boolean {
  const kind = getMe().principal.kind
  if (kind !== 'guardian' && kind !== 'youth') return false
  let done = false
  try { done = localStorage.getItem('vp_ios_guide_done') === '1' } catch { /* private mode */ }
  return isIos() && !isStandalone() && !done
}

function statusNotices(home: HomeData, o: BuildOpts): HTMLElement | null {
  const items: HTMLElement[] = []
  if (o.stale) items.push(notice(t('home.offline_stale'), { icon: 'wifiOff' }))
  if (o.pending > 0) {
    const n = notice(t('home.pending', { n: o.pending }), { icon: 'refresh', tone: 'sun' })
    n.dataset.pending = String(o.pending)
    items.push(n)
  }
  if (needsIosInstall()) {
    items.push(h('a', { class: 'notice notice--sun home__ios-note', href: '/installer' }, icon('smartphone'),
      h('div', null, h('strong', null, t('home.ios_install.title')), h('div', { class: 'small' }, t('home.ios_install.text'))), icon('chevronRight')))
  }
  for (const n of home.notices) {
    if (n.key === 'home.notice.new_stage') items.push(notice(t(n.key), { icon: 'flag', tone: 'kelp' }))
    else items.push(notice(t(n.key, { nickname: n.nickname }), { icon: 'sparkles', tone: 'kelp' }))
  }
  if (home.badges_unseen.length) {
    items.push(h('a', { class: 'notice notice--sun home__badge-note', href: '/maerker' }, icon('award'),
      h('div', null, t('home.new_badges', { n: home.badges_unseen.length })), icon('chevronRight')))
  }
  return items.length ? h('div', { class: 'stack stack--sm' }, items) : null
}

function weekHeader(home: HomeData, sailor: HomeSailor | null, child: boolean): HTMLElement {
  const w = home.week!
  const greeting = child && sailor
    ? h('div', { class: 'home__hello' },
        avatar(sailor.avatar_key, { size: 'lg', label: sailor.nickname, ring: true }),
        h('div', null, h('p', { class: 'home__hello-name' }, t('home.hello', { name: sailor.nickname })), h('p', { class: 'muted' }, t('home.child.sub'))))
    : null
  return h('header', { class: 'home__head' },
    greeting,
    h('div', { class: 'row row--between row--wrap' },
      h('h1', { class: child ? 'sr-only' : 'home__title' }, child ? t('home.child.title') : t('home.title')),
      h('span', { class: 'chip chip--navy' }, icon('calendar'), `${w.label} · ${formatDateRange(w.first_day, w.last_day)}`)))
}

function harbourCard(home: HomeData): HTMLElement {
  let title: string
  let text: string
  if (home.mode === 'harbour_stay' && home.next_tour) {
    title = t('home.harbour.title')
    text = t('home.harbour.text', { name: home.next_tour.name, date: formatDate(home.next_tour.start_date, 'long') })
  } else if (home.mode === 'before_first_tour' && home.next_tour) {
    title = t('home.before.title')
    text = t('home.before.text', { name: home.next_tour.name, date: formatDate(home.next_tour.start_date, 'long') })
  } else {
    title = t('home.after.title')
    text = t('home.after.text')
  }
  return card({ tone: 'sea', icon: 'anchor', title, text, level: 2 })
}

/** One small avatar + buoy per sailor (spec 4.3), plus the family's joint weeks. Tap a sailor to see their big buoys. */
function sailorRow(home: HomeData, current: HomeSailor | null, select: (id: string) => void): HTMLElement {
  const many = home.sailors.length > 1
  const chips = home.sailors.map(s => {
    const active = s.participant_id === current?.participant_id
    return h(many ? 'button' : 'div', {
      class: ['sailor-chip', active && many ? 'is-active' : ''], type: many ? 'button' : undefined,
      'aria-pressed': many ? String(active) : undefined,
      'aria-label': t('home.sailor.aria', { name: s.nickname, done: Math.min(s.sessions, s.goal), goal: s.goal }),
      onClick: many ? () => select(s.participant_id) : undefined,
    }, avatar(s.avatar_key, { size: 'sm' }), h('span', { class: 'sailor-chip__name' }, s.nickname), buoy({ value: Math.min(s.sessions, s.goal), max: s.goal, size: 'sm', label: '', delay: 100 }))
  })
  return h('div', { class: 'sailor-row' },
    h('div', { class: 'sailor-row__list' }, chips),
    h('div', { class: ['joint', home.family.joint_this_week ? 'joint--now' : ''], title: t('home.joint.hint') },
      icon('users'),
      h('span', null, t('home.joint.label', { n: home.family.joint_weeks_total }))))
}

function bigBuoys(home: HomeData, s: HomeSailor, child: boolean): HTMLElement {
  const done = s.sessions >= s.goal
  const caption = s.pause_week ? t('home.buoys.pause')
    : done ? t('home.buoys.done')
    : child ? t('home.buoys.child_hint', { n: s.goal - s.sessions })
    : t('home.buoys.hint', { name: s.nickname, n: s.goal - s.sessions })
  return h('section', { class: ['home__buoys', done ? 'is-done' : ''], 'aria-label': t('home.buoys.aria', { name: s.nickname }) },
    !child && home.sailors.length > 1 ? h('p', { class: 'home__buoys-name' }, avatar(s.avatar_key, { size: 'xs' }), s.nickname) : null,
    buoyPair(s.sessions, s.goal),
    h('p', { class: 'home__buoys-caption' }, caption))
}

/** Which pas is suggested first: A to begin the week, then B (spec 4.4). */
function suggestedKind(home: HomeData): 'A' | 'B' {
  const most = Math.max(0, ...home.sailors.map(s => s.sessions))
  return most % 2 === 0 ? 'A' : 'B'
}

function logButton(home: HomeData, o: BuildOpts): HTMLElement {
  const btn = button({
    label: t('home.log.button'), variant: 'sun', size: 'lg', block: true, icon: 'plus',
    onClick: () => {
      openLogSheet({
        home,
        suggested: suggestedKind(home),
        onSaved: (outcome, payload) => {
          void celebrateSaved({ home, outcome, payload }).then(() => o.afterSave())
        },
      })
    },
  })
  btn.dataset.testid = 'log-pas'
  return h('div', { class: 'home__log' }, btn)
}

function statRow(s: HomeSailor): HTMLElement {
  const j = s.joker
  const jokerHint = j?.policy === 'per_month' && j.month ? t('home.joker.month', { month: monthName(j.month) }) : t('home.joker.tour')
  // At the very start two big zeros read as failure: show a neutral line instead of the streak/weeks tiles.
  const fresh = s.streak === 0 && s.weeks_total === 0
  if (fresh) {
    return h('div', { class: [j ? 'grid-2' : 'stack', 'home__stats'] },
      notice(t('home.stat.first_week'), { icon: 'flame' }),
      j ? statCard({
        icon: 'lifeBuoy', label: t('home.stat.joker'),
        value: j.available ? t('home.joker.card_ready') : t('home.joker.card_used'),
        hint: j.available ? jokerHint : undefined,
      }) : null)
  }
  return h('div', { class: [j ? 'grid-3' : 'grid-2', 'home__stats'] },
    statCard({
      icon: 'flame', label: t('home.stat.streak'),
      value: s.streak, unit: t('home.stat.weeks_unit', { n: s.streak }),
      hint: s.longest_streak > s.streak ? t('home.stat.longest', { n: s.longest_streak }) : undefined,
    }),
    statCard({ icon: 'award', label: t('home.stat.weeks'), value: s.weeks_total, hint: t('home.stat.weeks_hint'), tone: 'sun' }),
    j ? statCard({
      icon: 'lifeBuoy', label: t('home.stat.joker'),
      value: j.available ? t('home.joker.card_ready') : t('home.joker.card_used'),
      hint: j.available ? jokerHint : undefined,
    }) : null,
  )
}

function streakNote(s: HomeSailor): string | null {
  switch (s.streak_note_key) {
    case 'home.streak.new_tour': return t('home.streak.new_tour')
    case 'home.streak.restart': return t('home.streak.restart')
    case 'home.streak.frozen': return t('home.streak.frozen')
    default: return null
  }
}

/** The child's family row: who has sailed this week (a dot, no details: spec 2.5). */
function familyDots(home: HomeData): HTMLElement | null {
  if (!home.others.length) return null
  return card({ title: t('home.family.title'), level: 2, class: 'home__family' },
    h('ul', { class: 'family-dots' }, home.others.map(p =>
      h('li', null,
        avatar(p.avatar_key, { size: 'md', dot: p.trained_this_week }),
        h('span', { class: 'family-dots__name' }, p.nickname),
        h('span', { class: 'sr-only' }, p.trained_this_week ? t('home.family.trained') : t('home.family.not_yet'))))),
    home.family.joint_this_week ? h('p', { class: 'small muted' }, t('home.family.joint_now')) : null)
}

/** A small route strip: the club's boat on its way, and what is next. */
function chartCard(home: HomeData): HTMLElement | null {
  const c = home.chart
  if (!c) return null
  const f = c.route_total_nm > 0 ? Math.max(0, Math.min(1, c.nm_total / c.route_total_nm)) : 0
  const x = 24 + f * 272
  const y = (px: number) => 44 + Math.sin((px - 24) / 272 * Math.PI * 2.4) * 9
  const pts = Array.from({ length: 28 }, (_, i) => { const px = 24 + (i / 27) * 272; return `${i ? 'L' : 'M'}${px.toFixed(1)} ${y(px).toFixed(1)}` }).join(' ')
  const done = Array.from({ length: Math.max(2, Math.round(f * 27) + 1) }, (_, i) => { const px = 24 + (i / Math.max(1, Math.round(f * 27))) * (x - 24); return `${i ? 'L' : 'M'}${px.toFixed(1)} ${y(px).toFixed(1)}` }).join(' ')
  const bx = x.toFixed(1)
  const by = (y(x) - 2).toFixed(1)
  const svg = raw(`<svg viewBox="0 0 320 84" aria-hidden="true" focusable="false">
    <rect width="320" height="84" rx="14" fill="#e3f0fa"/>
    <path d="M0 70q20-8 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0V84H0z" fill="#c4e0f4"/>
    <path d="${pts}" fill="none" stroke="#95c6ea" stroke-width="3" stroke-dasharray="2 7" stroke-linecap="round"/>
    <path d="${done}" fill="none" stroke="#1a56db" stroke-width="3.5" stroke-linecap="round"/>
    <circle cx="24" cy="${y(24).toFixed(1)}" r="5" fill="#fff" stroke="#1a56db" stroke-width="2.5"/>
    <g transform="translate(296 ${(y(296) - 20).toFixed(1)})"><path d="M0 0v22" stroke="#0b1f3a" stroke-width="2.4" stroke-linecap="round"/><path d="M1 1 13 5 1 10z" fill="#facc15"/></g>
    <g transform="translate(${bx} ${by})"><path d="M0 0v-17" stroke="#0b1f3a" stroke-width="2" stroke-linecap="round"/><path d="M1.5-16 11-3H1.5z" fill="#fff" stroke="#0b1f3a" stroke-width="1.2" stroke-linejoin="round"/><path d="M-1.5-12-9-3h7.5z" fill="#facc15"/><path d="M-11 0h22l-3 5h-16z" fill="#0b1f3a"/></g>
  </svg>`)
  const next = c.next_port
  return h('a', { class: 'card card--link chart-card', href: '/sokort' },
    h('div', { class: 'chart-card__svg' }, svg),
    h('div', { class: 'row row--between' },
      h('div', { class: 'stack stack--sm', style: '--stack-gap:2px' },
        h('span', { class: 'card__eyebrow' }, t('home.chart.eyebrow')),
        h('strong', null, home.mode !== 'tour' ? t('home.chart.ended')
          : next ? t('home.chart.next_port', { port: next.name, nm: formatNumber(next.nm_to) }) : t('home.chart.home')),
        h('span', { class: 'small muted' }, t('home.chart.total', { nm: formatNumber(c.nm_total), total: formatNumber(c.route_total_nm) }),
          c.family_nm ? ` · ${t('home.chart.family', { nm: formatNumber(c.family_nm) })}` : '')),
      h('span', { class: 'card__chevron', 'aria-hidden': 'true' }, icon('chevronRight'))))
}

/** "Ugens pas": who trained, who logged it (R2b), and undo for a mistake (guardian 7 days, logger 24 h). */
function weekSessions(o: BuildOpts): HTMLElement | null {
  const list = o.sessions
  if (list === null) return null
  const body = list.length === 0
    ? h('p', { class: 'small muted' }, t('home.sessions.empty'))
    : h('ul', { class: 'week-sessions' }, list.map(s => {
        const names = s.participants.map(p => p.nickname).join(', ')
        const row = h('li', { class: 'week-session', dataset: { sessionId: s.id } },
          h('div', { class: 'week-session__avatars', 'aria-hidden': 'true' }, s.participants.slice(0, 3).map(p => avatar(p.avatar_key, { size: 'xs' }))),
          h('div', { class: 'week-session__text' },
            h('strong', null, t(`log.kind.${s.kind}.title`), s.is_joint ? h('span', { class: 'chip chip--kelp week-session__joint' }, t('home.sessions.joint')) : null),
            h('span', { class: 'small' }, names),
            h('span', { class: 'caption muted' }, formatDate(s.performed_on, 'weekday'),
              s.logged_by ? ` · ${t('home.sessions.logged_by', { name: s.logged_by.nickname })}` : '')),
          s.can_undo
            ? h('button', {
                class: 'btn btn--ghost btn--sm week-session__undo', type: 'button',
                'aria-label': t('home.sessions.undo_aria', { kind: t(`log.kind.${s.kind}.title`), names }),
                onClick: () => confirmSheet({
                  title: t('home.sessions.undo_title'),
                  text: t('home.sessions.undo_text'),
                  confirmLabel: t('home.sessions.undo_confirm'),
                  onConfirm: async () => {
                    await del(`/api/sessions/${s.id}`)
                    toast(t('home.sessions.undone'))
                    void o.afterSave()
                  },
                }),
              }, t('home.sessions.undo'))
            : null)
        return row
      }))
  const section = card({ title: t('home.sessions.title'), level: 2, class: 'home__sessions' }, body)
  section.dataset.testid = 'week-sessions'
  return section
}

function crewBar(home: HomeData): HTMLElement | null {
  const own = home.crew?.crews.find(c => c.is_own)
  if (!home.crew || !own) return null
  return card({ title: own.name, eyebrow: t('home.crew.eyebrow'), level: 2 },
    own.score_pct === null || own.too_few
      ? h('p', { class: 'small muted' }, t('home.crew.too_few'))
      : [progressBar(own.score_pct / 100, t('home.crew.aria', { name: own.name, pct: own.score_pct }), 'sun'),
         h('p', { class: 'small' }, t('home.crew.score', { name: own.name, pct: own.score_pct }))])
}

function promptCards(home: HomeData): HTMLElement | null {
  const kind = getMe().principal.kind
  if (kind === 'child') return null
  if (home.prompts.weekly_due || home.prompts.final_due) {
    return card({ href: '/feedback', icon: 'messageCircle', tone: 'flat', title: t('home.feedback.title'), text: t(home.prompts.final_due ? 'home.feedback.final' : 'home.feedback.weekly') })
  }
  return null
}
