// Sådan virker appen (spec 11.8): a short explanation with a kids-language
// version. States plainly that parents and coaches can see the family's
// activity. Children open the kids version first.

import './more.css'
import { h } from '../dom'
import { t } from '../i18n'
import { getMe } from '../state'
import { card } from '../ui/card'

const ADULT = ['goal', 'log', 'alone_together', 'streak', 'chart', 'who_sees', 'privacy', 'problem'] as const
const KIDS = ['goal', 'log', 'buoys', 'joker', 'chart', 'who_sees', 'problem'] as const
const ICONS = { goal: 'flag', log: 'dumbbell', alone_together: 'users', streak: 'flame', chart: 'map', who_sees: 'shield', privacy: 'shield', problem: 'bug', buoys: 'lifeBuoy', joker: 'sparkles' } as const

let kidsPref: boolean | null = null

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)
  const kids = () => kidsPref ?? getMe().principal.kind === 'child'

  function paint(): void {
    const mode = kids() ? 'kids' : 'adult'
    const ids = kids() ? KIDS : ADULT
    const seg = h('div', { class: 'segmented', role: 'group', 'aria-label': t('help.version.label') },
      (['adult', 'kids'] as const).map(m => h('button', {
        type: 'button', 'aria-pressed': String(m === mode),
        onClick: () => { kidsPref = m === 'kids'; paint() },
      }, t(`help.version.${m}`))))
    view.replaceChildren(
      h('p', { class: ['lead', kids() ? 'help-kids' : ''] }, t('help.lead')),
      seg,
      h('div', { class: ['stack', kids() ? 'help--kids' : ''] }, ids.map(id =>
        card({ icon: ICONS[id], title: t(`help.${mode}.${id}.title`), text: t(`help.${mode}.${id}.text`), level: 2, tone: id === 'who_sees' ? 'sun' : 'default' }))))
  }
  paint()
}
