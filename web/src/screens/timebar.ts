// Time machine for admins in local/test: a slim bar at the top showing the
// app's time (which may be fake) with a picker, plus buttons that run the
// weekly jobs now. Never shown in prod (the API refuses there too).

import './more.css'
import { ApiError, get, post, put } from '../api'
import { h } from '../dom'
import { formatDate, formatTime, t, tOr, onLocaleChange } from '../i18n'
import { now } from '../clock'
import { getMe, isLocalOrTest, loadMe } from '../state'
import { rerender } from '../router'
import { button, withLoading } from '../ui/button'
import { openSheet } from '../ui/sheet'
import { toast } from '../ui/toast'

interface ClockState { allowed: boolean; fake: boolean; fake_now: string | null; now: string; wall_now: string }

const TZ = 'Europe/Copenhagen'

/** Offset of Copenhagen from UTC in minutes at the given instant. */
function offsetMinutes(at: Date): number {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' }).formatToParts(at).map(x => [x.type, x.value]))
  return (Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) - at.getTime()) / 60000
}

/** "2026-12-24T18:00" typed as Copenhagen wall time → ISO string with that offset. */
export function copenhagenIso(local: string): string {
  const asUtc = new Date(local + ':00Z')
  const off = offsetMinutes(new Date(asUtc.getTime() - offsetMinutes(asUtc) * 60000))
  const sign = off >= 0 ? '+' : '-'
  const abs = Math.abs(off)
  return `${local}:00${sign}${String(Math.floor(abs / 60)).padStart(2, '0')}:${String(abs % 60).padStart(2, '0')}`
}

/** The current app time as a value for <input type="datetime-local"> in Copenhagen time. */
function toLocalInput(d: Date): string {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).formatToParts(d).map(x => [x.type, x.value]))
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`
}

function visible(): boolean {
  const me = getMe()
  return me.principal.is_admin && isLocalOrTest(me)
}

/** Insert the bar above #app. Safe to call once at boot. */
export function mountTimebar(): void {
  const bar = h('div', { class: 'timebar', hidden: true })
  document.getElementById('app')?.before(bar)

  const paint = () => {
    bar.hidden = !visible()
    if (bar.hidden) return
    const fake = Boolean(getMe().env.fake_now)
    const n = now().toISOString()
    bar.replaceChildren(
      h('span', { class: 'timebar__time' }, t('admin.timebar.time', { time: `${formatDate(n, 'medium')} ${formatTime(n)}` }), fake ? h('span', { class: 'timebar__fake' }, t('admin.timebar.fake')) : null),
      h('button', { type: 'button', class: 'timebar__btn', onClick: openPanel }, t('admin.timebar.change')))
  }

  async function openPanel(): Promise<void> {
    let state: ClockState
    try { state = await get<ClockState>('/api/admin/clock') } catch (e) { toast(tOr(e instanceof ApiError ? e.messageKey : 'common.error.generic', ''), {}); return }
    const input = h('input', { class: 'input', type: 'datetime-local', id: 'tb-at', value: toLocalInput(new Date(state.now)) }) as HTMLInputElement
    const running = h('input', { type: 'checkbox', id: 'tb-run' }) as HTMLInputElement
    const fail = (e: unknown) => toast(tOr(e instanceof ApiError ? e.messageKey : 'common.error.generic', t('common.error.generic')))
    const refresh = async () => { await loadMe(); paint(); rerender() }
    const job = (path: string, doneKey: string) => (ev: MouseEvent) => {
      const btn = ev.currentTarget as HTMLElement
      void withLoading(btn, async () => { try { await post(path, {}); toast(t(doneKey), { tone: 'success' }); await refresh() } catch (e) { fail(e) } })
    }
    const handle = openSheet({
      title: t('admin.timebar.title'),
      content: () => h('div', { class: 'stack' },
        h('div', { class: 'field' }, h('label', { class: 'field__label', for: 'tb-at' }, t('admin.timebar.pick')), input),
        h('label', { class: 'check', for: 'tb-run' }, running, h('span', null, t('admin.timebar.running'))),
        h('div', { class: 'row row--wrap' },
          button({ label: t('admin.timebar.set'), onClick: async (ev) => {
            const btn = ev.currentTarget as HTMLElement
            if (!input.value) return
            await withLoading(btn, async () => { try { await put('/api/admin/clock', { at: copenhagenIso(input.value), running: running.checked }); handle.close(); await refresh() } catch (e) { fail(e) } })
          } }),
          state.fake ? button({ label: t('admin.timebar.real'), variant: 'secondary', onClick: async (ev) => {
            const btn = ev.currentTarget as HTMLElement
            await withLoading(btn, async () => { try { await put('/api/admin/clock', { at: null }); handle.close(); await refresh() } catch (e) { fail(e) } })
          } }) : null),
        h('h3', null, t('admin.timebar.jobs')),
        button({ label: t('admin.timebar.close_week'), variant: 'secondary', block: true, onClick: job('/api/admin/jobs/close-week', 'admin.timebar.done') }),
        button({ label: t('admin.timebar.reminders'), variant: 'secondary', block: true, onClick: job('/api/admin/jobs/send-reminders', 'admin.timebar.done') }),
        button({ label: t('admin.timebar.chart'), variant: 'secondary', block: true, onClick: job('/api/admin/jobs/update-chart', 'admin.timebar.done') })),
    })
  }

  window.addEventListener('vp:route', paint)
  onLocaleChange(paint)
  paint()
  window.setInterval(paint, 15000) // picks up a fake time that runs on
}
