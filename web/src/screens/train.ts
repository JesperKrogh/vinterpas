// "Træn nu" (plan section 2): pick a pas, then a guided session with a timer, then log it.
//
//   /traen                 picker (A, B, mikropas, langt pas, bonus with their times)
//   /traen/:kind?min=N     guided session; kind a|b|micro|long|bonus, min 6|10 for A/B
//                          optional ?p=<participant_id> (who is preselected at the end)
//                          optional ?base=A|B (which pas a langt pas / mikropas builds on)
//
// The timer is timestamp based: elapsed time = Date.now() minus the start, minus pauses. Ticks
// only redraw, so a background tab, a throttled timer or a locked phone never makes the session
// run long; when the page is visible again it jumps to the right step. Real elapsed time is what
// matters here, so it deliberately does not use the app clock (that is only for "today").
//
// Nothing about performance is recorded (spec 13): only that the pas was taken.

import './train.css'
import { ApiError } from '../api'
import { formatDate, t, tOr } from '../i18n'
import { today } from '../clock'
import { h, icon, reducedMotion } from '../dom'
import { getMe } from '../state'
import type { Params } from '../router'
import { setTitle } from '../ui/topbar'
import { button, withLoading } from '../ui/button'
import { card, notice } from '../ui/card'
import { emptyState, errorState, skeleton } from '../ui/states'
import { avatar, avatarToggle } from '../ui/avatar'
import { newId, saveSession, type SessionPayload } from '../offline/sync'
import { loadContent, tx, type Exercise, type PasContent } from './pasContent'
import { loadHome, type HomeData } from './homeShared'
import { celebrateSaved } from './celebrate'
import { FUN_EMOJI } from './logSheet'
import { buildSteps, positionAt, startOf, totalSeconds, type Step, type TrainKind } from './trainSteps'

export { buildSteps } from './trainSteps'

/** Ven Rundt: the long pas is offered from the third measuring week ("uge 53 + 1", spec 1c). Same rule as the log sheet. */
const LONG_FROM_WEEK: Record<string, number> = { 'ven-rundt': 3 }
const KINDS: Record<string, TrainKind> = { a: 'A', b: 'B', micro: 'micro', long: 'long', bonus: 'bonus' }
const TICK_MS = 250
const RING_R = 54
const RING_C = 2 * Math.PI * RING_R

function go(path: string): void {
  // The router listens for this event; importing navigate() here would make a cycle.
  window.dispatchEvent(new CustomEvent('vp:navigate', { detail: path }))
}

/** No tour running (harbour stay, before/after): training can't be logged, so nothing starts. */
function blocked(): boolean {
  const me = getMe()
  if (me.harbour_stay) return true
  return me.principal.kind !== 'anon' && !me.tour
}

function harbourCard(): HTMLElement {
  const me = getMe()
  const next = me.harbour_stay?.next_tour
  return emptyState({
    art: 'anchored',
    title: t('train.harbour.title'),
    text: next ? t('train.harbour.text', { tour: next.name, date: formatDate(next.start_date, 'weekdayLong') }) : t('train.harbour.text_none'),
    action: button({ label: t('train.harbour.exercises'), href: '/pas', variant: 'secondary', icon: 'dumbbell' }),
  })
}

function kindPath(kind: TrainKind): string {
  return kind === 'A' || kind === 'B' ? kind.toLowerCase() : kind
}

function minutesText(c: PasContent, kind: TrainKind): string {
  const m = c.types
  switch (kind) {
    case 'A': case 'B': return t('train.minutes_or', { a: m[kind].minutes.short, b: m[kind].minutes.normal })
    case 'micro': return t('train.minutes', { n: m.micro.minutes })
    case 'long': return t('train.minutes', { n: m.long.minutes })
    case 'bonus': return t('train.minutes_range', { min: m.bonus.minutes.min, max: m.bonus.minutes.max })
  }
}

export function render(root: HTMLElement, params: Params): (() => void) | void {
  const q = new URLSearchParams(location.search)
  if (!params.kind) return renderPicker(root, q)
  const kind = KINDS[params.kind.toLowerCase()]
  if (!kind) {
    root.append(h('div', { class: 'page' }, emptyState({ title: t('common.error.not_found_title'), text: t('common.error.not_found'), action: button({ label: t('train.title'), href: '/traen', variant: 'secondary' }) })))
    return
  }
  return renderSession(root, kind, q)
}

// ── Picker ─────────────────────────────────────────────────────────────────

function renderPicker(root: HTMLElement, q: URLSearchParams): void {
  const view = h('div', { class: 'page stack stack--lg train-picker' })
  root.append(view)
  const pq = q.get('p') ? `&p=${encodeURIComponent(q.get('p')!)}` : ''

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([60, 120, 120, 80, 80]))
    try {
      const c = await loadContent()
      if (blocked()) { view.replaceChildren(harbourCard()); return }
      const me = getMe()
      const week = me.tour?.week
      const showLong = !me.tour || !week || week.seq >= (LONG_FROM_WEEK[me.tour.key] ?? 1)
      const ts = c.time_summary

      const ab = (k: 'A' | 'B') => card({ title: t(`train.kind.${k}.title`), eyebrow: minutesText(c, k), text: t(`train.kind.${k}.sub`), class: 'train-pick' },
        h('div', { class: 'train-pick__lengths', role: 'group', 'aria-label': t('train.picker.choose_length', { pas: t(`train.kind.${k}.title`) }) },
          button({ label: t('train.length.short', { n: c.types[k].minutes.short }), href: `/traen/${k.toLowerCase()}?min=${c.types[k].minutes.short}${pq}`, variant: 'secondary' }),
          button({ label: t('train.length.normal', { n: c.types[k].minutes.normal }), href: `/traen/${k.toLowerCase()}?min=${c.types[k].minutes.normal}${pq}`, variant: 'primary' })))
      const simple = (k: TrainKind) => card({
        title: t(`train.kind.${k}.title`), eyebrow: minutesText(c, k), text: t(`train.kind.${k}.sub`),
        href: `/traen/${kindPath(k)}${pq ? `?${pq.slice(1)}` : ''}`, class: 'train-pick',
      })

      view.replaceChildren(
        h('div', { class: 'stack stack--sm' },
          h('h1', { class: 'page__title' }, t('train.title')),
          h('p', { class: 'lead' }, t('train.picker.lead')),
          h('p', { class: 'train-summary' }, icon('clock'), h('span', null, t('train.picker.summary', { min: ts.min, normal: ts.normal, max: ts.max })))),
        ...[ab('A'), ab('B'), simple('micro'), showLong ? simple('long') : null, simple('bonus')].filter((x): x is HTMLElement => !!x),
        button({ label: t('train.picker.all_exercises'), href: '/pas', variant: 'ghost', block: true, icon: 'dumbbell' }))
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }
  void load()
}

// ── Session ────────────────────────────────────────────────────────────────

function renderSession(root: HTMLElement, kind: TrainKind, q: URLSearchParams): () => void {
  const view = h('div', { class: 'train' })
  root.append(view)
  const disposers: (() => void)[] = []
  const cleanup = () => { while (disposers.length) { try { disposers.pop()!() } catch { /* ignore */ } } }

  const loggedIn = getMe().principal.kind !== 'anon'
  // Fetch Home early, so the end screen also works if the network drops mid-session (it has a cached copy).
  const fetchHome = (): Promise<HomeData | null> => loggedIn ? loadHome().then(r => r.home).catch(() => null) : Promise.resolve(null)
  let homePromise = fetchHome()
  const preselect = q.get('p')

  async function load(): Promise<void> {
    view.replaceChildren(h('div', { class: 'page' }, skeleton([80, 280, 80])))
    try {
      const c = await loadContent()
      if (blocked()) { view.replaceChildren(h('div', { class: 'page' }, closeRow(), harbourCard())); return }
      if (kind === 'bonus') return showBonus(c)
      showIntro(c)
    } catch (err) {
      view.replaceChildren(h('div', { class: 'page' }, errorState(err, () => void load())))
    }
  }

  function closeRow(): HTMLElement {
    return h('div', { class: 'train__top' },
      h('a', { class: 'btn btn--ghost train__close', href: '/traen' }, icon('chevronLeft'), h('span', null, t('train.intro.close'))))
  }

  // ── Intro: length, base pas, micro stations ─────────────────────────────
  function showIntro(c: PasContent): void {
    let minutes = kind === 'A' || kind === 'B'
      ? (Number(q.get('min')) === c.types[kind].minutes.short ? c.types[kind].minutes.short : c.types[kind].minutes.normal)
      : kind === 'long' ? c.types.long.minutes : c.types.micro.minutes
    let base: 'A' | 'B' = kind === 'A' || kind === 'B' ? kind : (q.get('base')?.toUpperCase() === 'B' ? 'B' : 'A')
    let micro = c.pas[base].exercises.slice(0, 3).map(e => e.id)

    const body = h('div', { class: 'stack' })
    const startBtn = button({ label: '', variant: 'sun', size: 'lg', block: true, icon: 'play', onClick: () => start() })
    startBtn.dataset.testid = 'train-start'

    function draw(): void {
      const steps = buildSteps(kind, minutes, c, { base, micro })
      const mins = Math.round(totalSeconds(steps) / 60)
      startBtn.querySelector('span')!.textContent = t('train.intro.start', { n: mins })
      const parts: (HTMLElement | null)[] = []
      if (kind === 'A' || kind === 'B') {
        parts.push(h('div', { class: 'field' },
          h('span', { class: 'field__label', id: 'train-len' }, t('train.length.label')),
          h('div', { class: 'segmented', role: 'group', 'aria-labelledby': 'train-len' },
            ([['short', c.types[kind].minutes.short], ['normal', c.types[kind].minutes.normal]] as const).map(([k, n]) => h('button', {
              type: 'button', 'aria-pressed': String(n === minutes), dataset: { min: String(n) },
              onClick: () => { minutes = n; draw() },
            }, t(`train.length.${k}`, { n }))))))
      }
      if (kind === 'long' || kind === 'micro') {
        parts.push(h('div', { class: 'field' },
          h('span', { class: 'field__label', id: 'train-base' }, t('train.intro.base')),
          h('div', { class: 'segmented', role: 'group', 'aria-labelledby': 'train-base' },
            (['A', 'B'] as const).map(b => h('button', {
              type: 'button', 'aria-pressed': String(b === base),
              onClick: () => { base = b; micro = c.pas[b].exercises.slice(0, 3).map(e => e.id); draw() },
            }, t(`train.kind.${b}.title`))))))
      }
      if (kind === 'micro') {
        parts.push(h('p', { class: 'muted' }, t('train.intro.micro', { n: micro.length })))
        parts.push(h('ol', { class: 'train-micro' }, micro.map((id, i) => {
          const e = findExercise(c, id)
          return h('li', { class: 'train-micro__item' },
            h('span', { class: 'train-micro__name' }, e ? tx(e.name) : id),
            h('button', {
              class: 'btn btn--ghost btn--sm', type: 'button', 'aria-label': t('train.action.swap_aria', { name: e ? tx(e.name) : id }),
              onClick: () => { micro[i] = nextSwap(c, base, micro, i); draw() },
            }, icon('refresh'), h('span', null, t('train.action.swap'))))
        })))
      } else {
        const rounds = steps.filter(s => s.type === 'work').length / Math.max(1, c.pas[base].exercises.length)
        parts.push(h('p', { class: 'muted' }, t('train.intro.rounds', { n: rounds, stations: c.pas[base].exercises.length, work: c.format.work_s, rest: c.format.rest_s })))
        parts.push(h('p', { class: 'small muted' }, t('train.intro.warm_cool', { n: kind === 'long' ? '1½' : '1' })))
        if (kind === 'long') parts.push(h('p', { class: 'small muted' }, t('train.intro.long_counts')))
      }
      body.replaceChildren(...parts.filter(Boolean) as HTMLElement[])
    }

    function start(): void {
      runSession(c, buildSteps(kind, minutes, c, { base, micro }), base, micro)
    }

    draw()
    setTitle(t(`train.kind.${kind}.title`))
    view.replaceChildren(h('div', { class: 'page stack stack--lg train-intro' },
      closeRow(),
      h('div', { class: 'stack stack--sm' },
        h('h1', { class: 'page__title' }, t(`train.kind.${kind}.title`)),
        h('p', { class: 'lead' }, t(`train.kind.${kind}.sub`))),
      body,
      notice(t('train.intro.ready'), { icon: 'info' }),
      startBtn))
  }

  // ── Bonus: no timer, just ideas and "log it" ─────────────────────────────
  function showBonus(c: PasContent): void {
    setTitle(t('train.kind.bonus.title'))
    // Prefer bonus ideas of their own if content/pas.json gets them; until then the long pas' options.
    const source: { da: string[]; en: string[] } = c.types.bonus.ideas ?? c.types.long.options
    const ideas = source[getMe().locale === 'en' ? 'en' : 'da'] ?? source.da
    const logBtn = button({ label: t('train.bonus.done'), variant: 'sun', size: 'lg', block: true, icon: 'check', onClick: () => void showDone(c, true, 'A') })
    logBtn.dataset.testid = 'train-bonus-done'
    view.replaceChildren(h('div', { class: 'page stack stack--lg' },
      closeRow(),
      h('div', { class: 'stack stack--sm' },
        h('h1', { class: 'page__title' }, t('train.kind.bonus.title')),
        h('p', { class: 'train-summary' }, icon('clock'), h('span', null, minutesText(c, 'bonus'))),
        h('p', { class: 'lead' }, t('train.bonus.lead'))),
      card({ title: t('train.bonus.ideas'), icon: 'sparkles', tone: 'sun', level: 2 },
        h('ul', { class: 'train-ideas' }, ideas.map(i => h('li', null, i)))),
      logBtn))
  }

  // ── The runner ──────────────────────────────────────────────────────────
  function runSession(c: PasContent, steps: Step[], base: 'A' | 'B', micro: string[]): void {
    const totalStations = steps.filter(s => s.type === 'work').length
    const still = reducedMotion()
    let accumulated = 0 // ms elapsed before the current run
    let startedAt: number | null = null // Date.now() when the current run began; null = paused
    let shown = -1
    let finished = false
    let timer = 0
    let lock: { release(): Promise<void> } | null = null

    const elapsed = () => accumulated + (startedAt !== null ? Date.now() - startedAt : 0)
    const setElapsed = (ms: number) => { accumulated = ms; if (startedAt !== null) startedAt = Date.now() }

    let lockPending = false
    async function acquireLock(): Promise<void> {
      type Sentinel = { release(): Promise<void>; addEventListener(type: 'release', cb: () => void): void }
      const wl = (navigator as Navigator & { wakeLock?: { request(type: 'screen'): Promise<Sentinel> } }).wakeLock
      if (!wl || lock || lockPending || finished || document.visibilityState !== 'visible') return
      lockPending = true
      try {
        const s = await wl.request('screen')
        // The session may have ended (or the page been hidden) while the request was in flight.
        if (finished || document.visibilityState !== 'visible') { void s.release().catch(() => { /* ignore */ }); return }
        s.addEventListener('release', () => { if (lock === s) lock = null })
        lock = s
      } catch { lock = null } finally { lockPending = false }
    }
    function releaseLock(): void {
      if (lock) { lock.release().catch(() => { /* already released */ }); lock = null }
    }
    function vibrate(ms: number | number[]): void {
      if (document.visibilityState === 'visible') { try { navigator.vibrate?.(ms) } catch { /* not supported */ } }
    }

    // ── Layout (built once, parts updated per step / tick) ────
    const progress = h('p', { class: 'train-run__progress' })
    const phase = h('p', { class: 'train-run__phase' })
    const ringFg = svg('circle', { class: 'ring__fg', cx: '60', cy: '60', r: String(RING_R), 'stroke-dasharray': String(RING_C), 'stroke-dashoffset': '0' })
    const ringNum = h('span', { class: 'ring__num', 'aria-hidden': 'true' })
    const ringSvg = svg('svg', { class: 'ring__svg', viewBox: '0 0 120 120', 'aria-hidden': 'true', focusable: 'false' },
      svg('circle', { class: 'ring__bg', cx: '60', cy: '60', r: String(RING_R) }), ringFg)
    const ring = h('div', { class: ['ring', still ? 'ring--still' : ''], role: 'timer', 'aria-live': 'off' }, ringSvg, ringNum)
    const title = h('h1', { class: 'train-run__title' })
    const media = h('div', { class: 'train-run__media' })
    const text = h('p', { class: 'train-run__text' })
    const why = h('p', { class: 'train-run__why' })
    const live = h('p', { class: 'sr-only', 'aria-live': 'polite' })
    const pauseBtn = h('button', { class: 'btn btn--primary btn--lg train-run__pause', type: 'button', onClick: () => togglePause() }) as HTMLButtonElement
    pauseBtn.dataset.testid = 'train-pause'
    const skipBtn = button({ label: t('train.action.skip'), variant: 'secondary', size: 'lg', iconAfter: 'chevronRight', onClick: () => skip() })
    skipBtn.dataset.testid = 'train-skip'
    const swapBtn = button({ label: t('train.action.swap'), variant: 'ghost', icon: 'refresh', onClick: () => swap() })
    const stopBtn = button({ label: t('train.action.stop'), variant: 'ghost', icon: 'x', onClick: () => askStop() })
    stopBtn.dataset.testid = 'train-stop'
    const pausedTag = h('p', { class: 'train-run__paused', hidden: true }, t('train.step.paused'))

    const stage = h('div', { class: 'train-run' },
      h('div', { class: 'train-run__top' }, progress, stopBtn),
      h('div', { class: 'train-run__main' },
        phase, ring, pausedTag, title, media, text, why, swapBtn),
      h('div', { class: 'train-run__controls' }, pauseBtn, skipBtn),
      live)
    view.replaceChildren(stage)
    setTitle(t(`train.kind.${kind}.title`))

    function exerciseFor(step: Step): Exercise | null {
      return step.exerciseId ? findExercise(c, step.exerciseId) : null
    }

    function showStep(i: number): void {
      const s = steps[i]
      const e = exerciseFor(s)
      stage.dataset.step = s.type
      // A rest belongs to the station just done, so the progress line doesn't jump back and forth.
      const station = s.station ?? (s.type === 'rest' ? steps[i - 1]?.station : undefined)
      progress.textContent = station ? t('train.step.station', { n: station, total: totalStations }) : t(`train.step.${s.type}`)
      phase.textContent = s.type === 'work' ? t(`train.kind.${kind}.title`) : s.type === 'rest' ? t('train.step.rest') : t(`train.step.${s.type}`)
      swapBtn.hidden = !(kind === 'micro' && s.type === 'work')
      why.replaceChildren()
      text.textContent = ''
      media.replaceChildren()
      if (s.type === 'work' && e) {
        title.textContent = tx(e.name)
        media.append(video(e))
        why.append(h('strong', null, t('train.step.why')), ' ', tx(e.why))
      } else if (s.type === 'rest') {
        const nextName = e ? tx(e.name) : t('train.step.cooldown')
        title.textContent = t('train.step.next', { name: nextName })
        if (e) media.append(video(e))
      } else {
        title.textContent = t(`train.step.${s.type}`)
        text.textContent = tx((s.type === 'warmup' ? c.warmup : c.cooldown)[base])
      }
      live.textContent = title.textContent
    }

    function video(e: Exercise): HTMLElement {
      const v = h('video', {
        class: 'train-run__video', src: `/animations/${e.id}.mp4`, muted: true, loop: true, playsinline: true,
        autoplay: !still, preload: 'auto', 'aria-label': t('train.step.video_label', { name: tx(e.name) }),
      }) as HTMLVideoElement
      v.muted = true
      // No animation for this station yet: just leave the space out.
      v.addEventListener('error', () => v.remove(), { once: true })
      return v
    }

    function tick(): void {
      if (finished) return
      const pos = positionAt(steps, elapsed() / 1000)
      if (pos.index >= steps.length) { finish(); return }
      if (pos.index !== shown) {
        if (shown !== -1) vibrate(60)
        shown = pos.index
        showStep(pos.index)
      }
      const s = steps[pos.index]
      const left = Math.max(0, Math.ceil(pos.left - 1e-6))
      ringNum.textContent = String(left)
      ring.setAttribute('aria-label', t('train.step.seconds_left', { n: left }))
      ringFg.setAttribute('stroke-dashoffset', String(RING_C * (1 - pos.left / s.seconds)))
    }

    function syncPause(): void {
      const paused = startedAt === null
      pauseBtn.replaceChildren(paused ? icon('play') : h('span', { class: 'train-pause-glyph', 'aria-hidden': 'true' }), h('span', null, paused ? t('train.action.resume') : t('train.action.pause')))
      pausedTag.hidden = !paused
      stage.classList.toggle('is-paused', paused)
    }
    function pause(): void {
      if (startedAt === null) return
      accumulated = elapsed(); startedAt = null; syncPause()
    }
    function resume(): void {
      if (startedAt !== null || finished) return
      startedAt = Date.now(); syncPause(); void acquireLock(); tick()
    }
    function togglePause(): void { if (startedAt === null) resume(); else pause() }
    function skip(): void {
      const pos = positionAt(steps, elapsed() / 1000)
      setElapsed(startOf(steps, pos.index + 1) * 1000)
      tick()
    }
    function swap(): void {
      const pos = positionAt(steps, elapsed() / 1000)
      const s = steps[pos.index]
      if (!s || s.type !== 'work' || kind !== 'micro') return
      const i = (s.station ?? 1) - 1
      micro[i] = nextSwap(c, base, micro, i)
      s.exerciseId = micro[i]
      showStep(pos.index)
    }

    function stopTimer(): void {
      window.clearInterval(timer)
      releaseLock()
      document.removeEventListener('visibilitychange', onVisible)
    }
    function finish(): void {
      finished = true
      stopTimer()
      vibrate([80, 60, 160])
      void showDone(c, true, base)
    }

    function askStop(): void {
      const wasRunning = startedAt !== null
      pause()
      const panel = h('div', { class: 'train-stop', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'train-stop-title' },
        h('div', { class: 'train-stop__box stack' },
          h('h2', { id: 'train-stop-title' }, t('train.stop.title')),
          h('p', { class: 'muted' }, t('train.stop.text')),
          button({ label: t('train.stop.continue'), variant: 'primary', size: 'lg', block: true, icon: 'play', onClick: () => { panel.remove(); if (wasRunning) resume() } }),
          button({ label: t('train.stop.log'), variant: 'secondary', size: 'lg', block: true, icon: 'check', onClick: () => { finished = true; stopTimer(); void showDone(c, false, base) } }),
          button({ label: t('train.stop.quit'), variant: 'ghost', block: true, onClick: () => { finished = true; stopTimer(); go(loggedIn ? '/' : '/pas') } })))
      panel.addEventListener('keydown', (ev) => {
        if ((ev as KeyboardEvent).key === 'Escape') { panel.remove(); if (wasRunning) resume() }
      })
      stage.append(panel)
      panel.querySelector<HTMLElement>('button')?.focus()
    }

    function onVisible(): void {
      if (document.visibilityState === 'visible') { tick(); if (startedAt !== null) void acquireLock() }
      else {
        // Nobody sees or hears the stations while the screen is off, so wait for them ("På pause", Fortsæt).
        pause()
        releaseLock()
      }
    }

    document.addEventListener('visibilitychange', onVisible)
    timer = window.setInterval(tick, TICK_MS)
    disposers.push(() => { finished = true; stopTimer() })
    startedAt = Date.now()
    syncPause()
    void acquireLock()
    tick()
  }

  // ── End screen: who was there, save ─────────────────────────────────────
  async function showDone(c: PasContent, complete: boolean, base: 'A' | 'B'): Promise<void> {
    const head = h('div', { class: 'train-done__head stack stack--sm' },
      h('div', { class: 'train-done__badge', 'aria-hidden': 'true' }, icon('sailboat')),
      h('h1', { class: 'page__title' }, complete ? t('train.done.title') : t('train.done.title_early')),
      h('p', { class: 'lead' }, t('train.done.counts')))
    const page = h('div', { class: 'page stack stack--lg train-done', dataset: { testid: 'train-done' } }, head)
    view.replaceChildren(page)
    window.scrollTo(0, 0)

    if (!loggedIn) {
      page.append(notice(t('train.done.anon_text'), { icon: 'logIn' }),
        button({ label: t('train.done.login'), href: '/', variant: 'primary', size: 'lg', block: true, icon: 'logIn' }))
      return
    }
    const wait = skeleton([120, 60])
    page.append(wait)
    const home = await homePromise
    wait.remove()
    if (!home) {
      page.append(errorState(new Error('home'), () => { homePromise = fetchHome(); void showDone(c, complete, base) }))
      return
    }
    if (home.mode !== 'tour' || !home.tour) {
      page.append(notice(t('train.done.not_in_tour'), { icon: 'anchor' }),
        button({ label: t('train.done.home'), href: '/', variant: 'secondary', block: true, icon: 'home' }))
      return
    }
    page.append(...saveForm(home, base))
  }

  function saveForm(home: HomeData, base: 'A' | 'B'): HTMLElement[] {
    interface Person { id: string; nickname: string; avatar_key: string; active: boolean }
    const isChild = home.viewer.kind === 'child' || home.viewer.kind === 'youth'
    const everyone: Person[] = [
      ...home.sailors.map(s => ({ id: s.participant_id, nickname: s.nickname, avatar_key: s.avatar_key, active: s.status === 'active' })),
      ...home.others.map(p => ({ id: p.participant_id, nickname: p.nickname, avatar_key: p.avatar_key, active: true })),
    ]
    // R2b: a child or young person is always in the pas they log.
    const me = isChild ? everyone.find(p => p.id === home.viewer.participant_id) ?? null : null
    const others = everyone.filter(p => p.id !== me?.id)
    const pre = preselect && everyone.some(p => p.id === preselect) ? preselect : null
    // Default is everyone (a family pas counts for each), so ?p= only makes sure that person is included.
    const chosen = new Set<string>(isChild
      ? [me?.id, pre].filter((x): x is string => !!x)
      : everyone.filter(p => p.active).map(p => p.id))
    if (!isChild && pre) chosen.add(pre)
    let fun: 1 | 2 | 3 | null = null
    const id = newId() // one id per screen: a double tap never logs two pas

    const gem = button({ label: t('train.done.save'), variant: 'sun', size: 'lg', block: true, icon: 'check', onClick: () => void save() }) as HTMLButtonElement
    gem.dataset.testid = 'train-save'
    const needHint = h('p', { class: 'small muted', hidden: true }, t('train.done.none'))
    const sync = () => { gem.disabled = chosen.size === 0; needHint.hidden = chosen.size > 0 }
    const toggle = (p: Person) => avatarToggle({
      key: p.avatar_key, name: p.nickname, pressed: chosen.has(p.id),
      onChange: on => { if (on) chosen.add(p.id); else chosen.delete(p.id); sync() },
    })
    const who = isChild
      ? h('section', { class: 'log__section' },
          h('h2', { class: 'log__label' }, t('train.done.who_child')),
          me ? h('div', { class: 'log__me' }, avatar(me.avatar_key, { size: 'md' }), h('strong', null, t('train.done.you', { name: me.nickname })), h('span', { class: 'log__me-check', 'aria-hidden': 'true' }, icon('check'))) : null,
          others.length ? [h('h3', { class: 'log__label log__label--sub' }, t('train.done.anyone')), h('div', { class: 'log__people' }, others.map(toggle))] : null)
      : h('section', { class: 'log__section' },
          h('h2', { class: 'log__label' }, t('train.done.who')),
          h('div', { class: 'log__people' }, everyone.map(toggle)),
          needHint)

    // The pilot asks the smiley question after saving (celebrate.ts); otherwise it is offered here.
    const smileys = home.tour?.features?.feedback ? null : h('section', { class: 'log__section' },
      h('h2', { class: 'log__label', id: 'train-fun-label' }, t('train.done.fun')),
      h('div', { class: 'fun-row', role: 'radiogroup', 'aria-labelledby': 'train-fun-label' },
        ([3, 2, 1] as const).map(v => h('button', {
          class: 'fun-btn', type: 'button', role: 'radio', 'aria-checked': 'false', 'aria-label': t(`log.fun.${v}`), dataset: { fun: String(v) },
          onClick: (ev: Event) => {
            fun = fun === v ? null : v
            ;(ev.currentTarget as HTMLElement).parentElement!.querySelectorAll('button').forEach(b => b.setAttribute('aria-checked', String(Number((b as HTMLElement).dataset.fun) === fun)))
          },
        }, FUN_EMOJI[v]))))

    const errorBox = h('div', { hidden: true, role: 'alert' })
    sync()

    async function save(): Promise<void> {
      if (chosen.size === 0) return
      const payload: SessionPayload = {
        id, performed_on: today(), kind, participant_ids: [...chosen],
        ...(kind === 'long' ? { long_base: base } : {}),
        ...(fun ? { fun } : {}),
      }
      errorBox.hidden = true
      try {
        const outcome = await withLoading(gem, () => saveSession(payload))
        await celebrateSaved({ home, outcome, payload })
        go('/')
      } catch (err) {
        const key = err instanceof ApiError ? err.messageKey : 'common.error.generic'
        errorBox.replaceChildren(notice(tOr(key, t('common.error.generic')), { icon: 'info' }))
        errorBox.hidden = false
      }
    }

    return [
      h('div', { class: 'log stack stack--lg' }, who, smileys),
      errorBox,
      h('div', { class: 'stack stack--sm' },
        gem,
        button({ label: t('train.done.skip'), variant: 'ghost', block: true, onClick: () => go('/') })),
    ]
  }

  void load()
  return cleanup
}

function findExercise(c: PasContent, id: string): Exercise | null {
  for (const p of Object.values(c.pas)) {
    const e = p.exercises.find(x => x.id === id)
    if (e) return e
  }
  return null
}

/** The next station of the base pas that isn't already in the mikropas. */
function nextSwap(c: PasContent, base: 'A' | 'B', micro: string[], i: number): string {
  const pool = c.pas[base].exercises.map(e => e.id)
  const start = pool.indexOf(micro[i])
  for (let k = 1; k <= pool.length; k++) {
    const candidate = pool[(start + k + pool.length) % pool.length]
    if (!micro.includes(candidate)) return candidate
  }
  return micro[i]
}

function svg(tag: string, attrs: Record<string, string>, ...children: Element[]): SVGElement {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v)
  el.append(...children)
  return el
}
