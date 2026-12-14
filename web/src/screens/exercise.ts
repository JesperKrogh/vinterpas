// One station (spec 1d): name, looping animation, "Sådan gør du", Træner,
// Hvorfor i jollen, lettere/sværere.

import './more.css'
import { h } from '../dom'
import { t } from '../i18n'
import type { Params } from '../router'
import { setTitle } from '../ui/topbar'
import { button } from '../ui/button'
import { card } from '../ui/card'
import { reducedMotion } from '../dom'
import { emptyState, errorState, skeleton } from '../ui/states'
import { findPas, loadContent, tx } from './pasContent'

export function render(root: HTMLElement, params: Params): void {
  const view = h('div', { class: 'page stack stack--lg ex-detail' })
  root.append(view)

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([280, 100, 100]))
    try {
      const c = await loadContent()
      const found = findPas(c, params.pas)
      const idx = found ? found.pas.exercises.findIndex(e => e.id === params.exercise) : -1
      if (!found || idx < 0) {
        view.replaceChildren(emptyState({ title: t('exercises.exercise.not_found'), action: button({ label: t('exercises.title'), href: '/pas', variant: 'secondary' }) }))
        return
      }
      const list = found.pas.exercises
      const e = list[idx]
      const lower = found.key.toLowerCase()
      setTitle(tx(e.name), `${t(`exercises.type.${lower}`)} · ${t('exercises.pas.station', { n: idx + 1 })}`)
      const still = reducedMotion()
      const video = h('video', {
        class: 'ex-video', src: `/animations/${e.id}.mp4`, muted: true, loop: true, playsinline: true,
        autoplay: !still, controls: still, preload: 'auto', 'aria-label': t('exercises.exercise.video_label', { name: tx(e.name) }),
      }, t('exercises.exercise.video_fallback'))
      video.muted = true
      const prev = list[idx - 1], next = list[idx + 1]
      view.replaceChildren(
        h('div', { class: 'ex-media' }, video),
        h('div', { class: 'stack stack--sm' },
          h('h1', { class: 'page__title' }, tx(e.name)),
          h('p', { class: 'lead' }, tx(e.how))),
        card({ tone: 'sea', icon: 'dumbbell', title: t('exercises.exercise.trains'), text: tx(e.trains), level: 2 }),
        card({ tone: 'sun', icon: 'sailboat', title: t('exercises.exercise.why'), text: tx(e.why), level: 2 }),
        h('div', { class: 'grid-2' },
          card({ title: t('exercises.exercise.easier'), text: tx(e.easier), level: 2, tone: 'flat' }),
          card({ title: t('exercises.exercise.harder'), text: tx(e.harder), level: 2, tone: 'flat' })),
        h('div', { class: 'stack stack--sm' },
          next ? button({ label: t('exercises.exercise.next', { name: tx(next.name) }), href: `/pas/${lower}/${next.id}`, iconAfter: 'arrowRight', block: true }) : null,
          prev ? button({ label: t('exercises.exercise.prev', { name: tx(prev.name) }), href: `/pas/${lower}/${prev.id}`, variant: 'secondary', block: true }) : null,
          button({ label: t('exercises.exercise.back_to_pas', { pas: found.key }), href: `/pas/${lower}`, variant: 'ghost', block: true })))
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  void load()
}
