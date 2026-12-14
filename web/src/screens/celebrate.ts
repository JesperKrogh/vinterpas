// After a pas is saved (spec 4.4): the boat speeds off, a bigger celebration when the week
// reaches 2 of 2, then (pilot) one tap on a smiley. Everything here is calm and positive.

import { post } from '../api'
import { t } from '../i18n'
import { h } from '../dom'
import { setQueuedFun, type SaveOutcome, type SessionPayload } from '../offline/sync'
import { toast } from '../ui/toast'
import { celebrate } from '../ui/celebrate'
import { syncAppBadge } from '../appBadge'
import { openSheet } from '../ui/sheet'
import type { HomeData } from './homeShared'
import { FUN_EMOJI } from './logSheet'

export interface CelebrateSavedOptions {
  home: HomeData
  outcome: SaveOutcome
  payload: SessionPayload
}

/** Show the celebration, then the one-tap fun question. Resolves when everything has closed. */
export async function celebrateSaved(o: CelebrateSavedOptions): Promise<void> {
  const { home, outcome, payload } = o
  const viewerId = home.viewer.participant_id
  const isChild = home.viewer.kind !== 'guardian'
  const queued = outcome.status === 'queued'

  // ADR-021: a prøvepas before the first tour scores nothing, so no "week is home" talk.
  const practice = home.mode === 'before_first_tour'
  // Who reached 2 of 2 with this pas. Offline we work it out from what Home showed.
  const reached = practice ? [] : outcome.status === 'sent'
    ? outcome.result.celebration.goal_reached
    : home.sailors.filter(s => payload.participant_ids.includes(s.participant_id) && s.status === 'active' && s.sessions + 1 === s.goal).map(s => s.participant_id)
  const names = home.sailors.filter(s => reached.includes(s.participant_id)).map(s => s.nickname)
  const big = !practice && reached.length > 0
  if (big) syncAppBadge(home.sailors.map(s => reached.includes(s.participant_id) ? { ...s, sessions: s.goal } : s))

  // A 3rd or later session this week for someone already home: calm, no points talk.
  const extra = !big && home.sailors.some(x => payload.participant_ids.includes(x.participant_id) && x.status === 'active' && x.sessions >= x.goal)
  const extraYou = extra && isChild

  const title = practice ? t('log.celebrate.practice') : extra ? t(extraYou ? 'log.celebrate.extra_child' : 'log.celebrate.extra') : big
    ? (isChild && reached.includes(viewerId) ? t('log.celebrate.week_done_you') : t('log.celebrate.week_done'))
    : t('log.celebrate.saved')
  const text = practice ? t('log.celebrate.practice_text') : extra ? t(extraYou ? 'log.celebrate.extra_child_text' : 'log.celebrate.extra_text') : big && !(isChild && reached.includes(viewerId))
    ? t('log.celebrate.week_done_names', { names: listNames(names) })
    : big ? t('log.celebrate.week_done_you_text') : (isChild ? t('log.celebrate.saved_child') : t('log.celebrate.saved_text'))

  await celebrate({ title, text, big })
  const badges = outcome.status === 'sent' ? outcome.result.celebration.new_badges : []
  if (home.tour?.features?.feedback) await askFun(payload, queued)
  // After the question, so the toasts never cover it.
  if (queued) toast(t('common.state.saved_offline'), { tone: 'offline', duration: 4200 })
  if (badges.length) toast(t('log.celebrate.new_badge'), { tone: 'success', icon: 'award', duration: 4200 })
}

function listNames(names: string[]): string {
  if (names.length <= 1) return names[0] ?? ''
  return `${names.slice(0, -1).join(', ')} ${t('log.celebrate.and')} ${names[names.length - 1]}`
}

/** The pilot's one-tap question (spec 1b): 😃 🙂 😕. Skipping is just as fine. */
function askFun(payload: SessionPayload, queued: boolean): Promise<void> {
  return new Promise(resolve => {
    const answer = async (fun: 1 | 2 | 3) => {
      handle.close()
      toast(t('log.celebrate.fun_thanks'), { tone: 'success' })
      try {
        // A session still in the outbox carries the answer along; otherwise send it now.
        const patched = queued ? await setQueuedFun(payload.id, fun) : false
        if (!patched) await post('/api/feedback/fun', { session_id: payload.id, fun })
      } catch { /* the question is optional: never bother the user about it */ }
    }
    const handle = openSheet({
      title: t('log.celebrate.fun_title'),
      onClose: () => resolve(),
      content: h('div', { class: 'fun-ask stack' },
        h('p', { class: 'muted' }, t('log.celebrate.fun_text')),
        h('div', { class: 'fun-row fun-row--big' },
          ([3, 2, 1] as const).map(v => h('button', {
            class: 'fun-btn fun-btn--big', type: 'button', 'aria-label': t(`log.fun.${v}`), dataset: { fun: String(v) },
            onClick: () => void answer(v),
          }, FUN_EMOJI[v], h('span', null, t(`log.fun.${v}`))))),
        h('button', { class: 'btn btn--ghost btn--block', type: 'button', onClick: () => handle.close() }, h('span', null, t('log.celebrate.fun_skip')))),
    })
  })
}
