// Øvelser (spec 1c/1d): the two sessions, the long and the micro session, and
// the six stations of each pas. Works without a login and offline (the
// service worker keeps /pas pages and the content).

import './more.css'
import { h } from '../dom'
import { getLocale, t } from '../i18n'
import type { Params } from '../router'
import { button } from '../ui/button'
import { card } from '../ui/card'
import { emptyState, errorState, skeleton } from '../ui/states'
import { animationUrl, findPas, loadContent, phaseBlock, tx, type L10n, type PasContent, type PhaseBlock } from './pasContent'
import { formatMinutes } from '../time'

export function render(root: HTMLElement, params: Params): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([90, 160, 160]))
    try {
      const c = await loadContent()
      if (params.pas) paintPas(c, params.pas)
      else paintOverview(c)
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  function paintOverview(c: PasContent): void {
    const f = c.format
    view.replaceChildren(
      h('div', { class: 'stack stack--sm' },
        h('h1', { class: 'page__title' }, t('exercises.title')),
        h('p', { class: 'lead' }, t('exercises.intro')),
        h('p', { class: 'caption' }, t('exercises.format'))),
      h('div', { class: 'stack ex-cards' }, (['A', 'B'] as const).map(k => card({
        eyebrow: t(`exercises.type.${k.toLowerCase()}`),
        title: tx(c.pas[k].title),
        icon: 'dumbbell',
        href: `/pas/${k.toLowerCase()}`,
        level: 2,
      }, c.pas[k].focus ? h('p', { class: 'card__text' }, tx(c.pas[k].focus!)) : null,
        h('p', { class: 'card__text' }, `${t('exercises.pas.stations', { n: c.pas[k].exercises.length })} · ${t('exercises.pas.rounds_standard')}`),
        h('span', { class: 'chip chip--kelp' }, t('exercises.counts_as'))))),
      h('div', { class: 'stack stack--lg ex-cards' },
        card({ tone: 'sea', icon: 'clock', title: t('exercises.long.title'), level: 2, text: t('exercises.long.text', { n: formatMinutes(c.types.long.minutes) }) },
          h('ul', { class: 'bullets' }, (c.types.long.options[getLocale()] ?? []).map(o => h('li', null, o))),
          h('span', { class: 'chip chip--kelp' }, t('exercises.counts_as'))),
        card({ tone: 'sea', icon: 'sparkles', title: t('exercises.micro.title'), level: 2, text: t('exercises.micro.text', { n: 3 }) },
          h('span', { class: 'chip chip--kelp' }, t('exercises.counts_as')))),
      h('p', { class: 'caption center' }, t('exercises.format_short', { work: f.work_s, rest: f.switch_s })))
  }

  function paintPas(c: PasContent, id: string): void {
    const found = findPas(c, id)
    if (!found) {
      view.replaceChildren(emptyState({ title: t('exercises.title'), text: t('exercises.pas.not_found'), action: button({ label: t('exercises.title'), href: '/pas', variant: 'secondary' }) }))
      return
    }
    const { key, pas } = found
    const lower = key.toLowerCase()
    view.classList.add('ex-pas')
    view.replaceChildren(
      h('div', { class: 'stack stack--sm ex-pas__head' },
        h('span', { class: 'eyebrow' }, t(`exercises.type.${lower}`)),
        h('h1', { class: 'page__title' }, tx(pas.title)),
        h('p', { class: 'muted' }, t('exercises.pas.how_it_works_text')),
        h('div', { class: 'row row--wrap' },
          h('span', { class: 'chip' }, t('exercises.pas.rounds_learning')),
          h('span', { class: 'chip chip--navy' }, t('exercises.pas.rounds_standard')),
          h('span', { class: 'chip chip--kelp' }, t('exercises.counts_as')))),
      phaseCard('flame', t('exercises.pas.warmup'), c.warmup[key], 'ex-pas__warm'),
      h('section', { class: 'stack stack--sm ex-pas__stations', 'aria-labelledby': 'ex-st' },
        h('div', { class: 'section-title' }, h('h2', { id: 'ex-st' }, t('exercises.pas.stations_title')), h('span', { class: 'caption' }, t('exercises.format'))),
        h('ol', { class: 'list' }, pas.exercises.map((e, i) =>
          h('li', null, h('a', { class: 'list__item station', href: `/pas/${lower}/${e.id}` },
            h('span', { class: 'station__n', 'aria-hidden': 'true' }, String(i + 1)),
            h('span', { class: 'list__label' }, tx(e.name), h('span', { class: 'caption station__sub' }, tx(e.trains))),
            h('span', { class: 'list__chev', 'aria-hidden': 'true' }, '›')))))),
      phaseCard('heart', t('exercises.pas.cooldown'), c.cooldown[key], 'ex-pas__cool'),
      button({ label: t('exercises.title'), href: '/pas', variant: 'secondary', icon: 'chevronLeft', class: 'ex-pas__back' }))
  }

  void load()
}

/** Warm-up or stretching: the summary and, when the content has them, each
 * step with a still of its animation that plays when tapped. */
function phaseCard(iconName: 'flame' | 'heart', title: string, v: PhaseBlock | L10n | undefined, cls = ''): HTMLElement {
  const block = phaseBlock(v)
  if (!block) return card({ icon: iconName, title, text: tx(v as L10n | undefined), level: 2, tone: 'flat', class: cls })
  return card({ icon: iconName, title, text: tx(block.summary), level: 2, tone: 'flat', class: cls },
    h('p', { class: 'caption' }, t('exercises.pas.phase_play')),
    h('ol', { class: 'phase-steps' }, block.steps.map(s => {
      const media = s.animation
        ? h('video', {
            class: 'phase-steps__video', src: `${animationUrl(s.animation)}#t=2`, muted: true, playsinline: true,
            preload: 'metadata', 'aria-label': t('exercises.exercise.video_label', { name: tx(s.name) }),
            onClick: (ev: Event) => {
              const el = ev.currentTarget as HTMLVideoElement
              if (el.paused) { el.loop = true; void el.play().catch(() => undefined) } else el.pause()
            },
          })
        : null
      if (media) (media as HTMLVideoElement).muted = true
      return h('li', { class: 'phase-steps__item' }, media,
        h('div', { class: 'stack stack--sm', style: '--stack-gap:2px;min-width:0' },
          h('strong', null, tx(s.name)),
          h('span', { class: 'caption' }, `${tx(s.how)} · ${t('exercises.pas.step_seconds', { n: s.seconds })}`)))
    })))
}
