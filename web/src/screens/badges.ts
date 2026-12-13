// Mærker (spec 4.7): earned badges as medals with their names, and "?" tiles
// for the ones not found yet. The API never sends criteria, so locked tiles
// can't give any away. Opening the screen marks the new ones as seen.

import './more.css'
import { get, post } from '../api'
import { h, raw } from '../dom'
import { formatDate, has, t } from '../i18n'
import { emptyState, errorState, skeleton } from '../ui/states'
import { medalSvg } from './badgeArt'

interface Earned { key: string; participant_id: string | null; nickname: string | null; family: boolean; awarded_at: string; seen: boolean }
interface BadgesData { earned: Earned[]; locked_count: number }

const LOCKED_SHOWN = 6

/** Name and story of a badge; harbour badges (havn_<slug>) are built from the port's name. */
function texts(key: string): { name: string; desc: string } {
  if (has(`badges.name.${key}`)) return { name: t(`badges.name.${key}`), desc: t(`badges.desc.${key}`) }
  if (key.startsWith('havn_')) {
    const slug = key.slice(5)
    const port = has(`badges.port.${slug}`) ? t(`badges.port.${slug}`) : slug.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
    return { name: t('badges.port_name', { port }), desc: t('badges.port_desc', { port }) }
  }
  return { name: t('badges.name.unknown'), desc: t('badges.desc.unknown') }
}

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([60, 220, 140]))
    try {
      const d = await get<BadgesData>('/api/badges')
      paint(d)
      if (d.earned.some(b => !b.seen)) post('/api/badges/seen', {}).catch(() => { /* seen again next time */ })
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  function tile(b: Earned): HTMLElement {
    const { name, desc } = texts(b.key)
    return h('li', { class: ['badge', b.seen ? '' : 'is-new'] },
      h('span', { class: 'badge__medal' }, raw(medalSvg(b.key, b.family)), b.seen ? null : h('span', { class: 'chip chip--sun badge__new' }, t('badges.new'))),
      h('span', { class: 'badge__name' }, name),
      b.nickname ? h('span', { class: 'badge__who' }, b.nickname) : null,
      h('span', { class: 'badge__desc' }, desc),
      h('span', { class: 'caption' }, t('badges.earned_on', { date: formatDate(b.awarded_at, 'short') })))
  }

  function group(title: string, items: Earned[]): HTMLElement | null {
    if (!items.length) return null
    return h('section', { class: 'stack stack--sm' },
      h('div', { class: 'section-title' }, h('h2', null, title)),
      h('ul', { class: 'badge-grid' }, items.map(tile)))
  }

  function paint(d: BadgesData): void {
    const family = d.earned.filter(b => b.family)
    const personal = d.earned.filter(b => !b.family)
    const shown = Math.min(d.locked_count, LOCKED_SHOWN)
    const parts: (HTMLElement | null)[] = [
      h('div', { class: 'stack stack--sm' }, h('p', { class: 'lead' }, d.earned.length ? t('badges.summary', { n: d.earned.length }) : t('badges.empty'))),
      group(t('badges.mine'), personal),
      group(t('badges.family'), family),
      d.locked_count > 0 ? h('section', { class: 'stack stack--sm' },
        h('div', { class: 'section-title' }, h('h2', null, t('badges.locked.title'))),
        h('ul', { class: 'badge-grid' }, Array.from({ length: shown }, () =>
          h('li', { class: 'badge badge--locked', role: 'img', 'aria-label': t('badges.locked.label') },
            h('span', { class: 'medal medal--locked badge__medal', 'aria-hidden': 'true' }, '?')))),
        h('p', { class: 'muted small' }, t('badges.locked.text', { n: d.locked_count }))) : null,
    ]
    const real = parts.filter((p): p is HTMLElement => p !== null)
    view.replaceChildren(...real)
    if (!d.earned.length && !d.locked_count) view.replaceChildren(emptyState({ title: t('badges.title'), text: t('badges.empty') }))
  }

  void load()
}
