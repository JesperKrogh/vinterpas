// Søkort (spec 4.5): the active tour's route as an SVG sea chart with harbour
// milestones, the club boat and the family's own contribution. Only the
// club's total and the viewer's own family are shown, never other families.

import './more.css'
import { get } from '../api'
import { escape, h, raw } from '../dom'
import { formatNumber, getLocale, t } from '../i18n'
import { button } from '../ui/button'
import { card, notice, progressBar } from '../ui/card'
import { emptyState, errorState, skeleton } from '../ui/states'
import { buildRoute, fullPath, positionAt, sailedPath, type ChartPort, type Side } from './chartGeo'

interface ChartData {
  mode: 'tour' | 'harbour_stay' | 'before_first_tour' | 'after_last_tour'
  tour: { id: string; key: string; name: string } | null
  route_total_nm: number | null
  nm_total: number
  extra_lap: { nm: number } | null
  ports: ChartPort[]
  family_nm: number | null
  next_port: { name: string; nm_to: number } | null
  week_progress: { seq: number; label: string; nm_added: number; nm_total: number; stage: number }[]
}

const nm1 = (n: number) => formatNumber(n, 1)

export function render(root: HTMLElement): void {
  const view = h('div', { class: 'page stack stack--lg' })
  root.append(view)

  async function load(): Promise<void> {
    view.replaceChildren(skeleton([120, 360, 90]))
    try {
      paint(await get<ChartData>('/api/chart', { locale: getLocale() }))
    } catch (err) {
      view.replaceChildren(errorState(err, () => void load()))
    }
  }

  function paint(d: ChartData): void {
    if (!d.tour || !d.ports.length || !d.route_total_nm) {
      view.classList.remove('sc-layout')
      view.replaceChildren(emptyState({ title: t('chart.empty.title'), text: t('chart.empty.text'), action: button({ label: t('common.action.go_home'), href: '/', variant: 'secondary', icon: 'home' }) }))
      return
    }
    const total = Number(d.route_total_nm)
    const done = Math.min(Number(d.nm_total), total)
    const extra = d.extra_lap ? Number(d.extra_lap.nm) : 0
    const ended = d.mode === 'harbour_stay' || d.mode === 'after_last_tour'

    const summary = card({ tone: 'navy', eyebrow: d.tour.name, class: 'sc-summary' },
      h('div', { class: 'sc-summary__row' },
        h('span', { class: 'sc-summary__num num' }, nm1(Number(d.nm_total))),
        h('span', { class: 'sc-summary__unit' }, t('chart.club.of', { total: nm1(total) }))),
      progressBar(done / total, t('chart.club.label'), 'sun'),
      nextLine(d))

    // Three groups in reading order: they stack on a phone; on a desktop the map takes
    // the left column and the numbers sit beside it (ADR-022).
    const group = (cls: string, items: (HTMLElement | null)[]) =>
      h('div', { class: `sc-layout__${cls} stack stack--lg` }, items.filter((p): p is HTMLElement => p !== null))
    view.classList.add('sc-layout')
    view.replaceChildren(
      group('top', [summary, ended ? notice(t('chart.ended')) : d.mode === 'before_first_tour' ? notice(t('chart.before')) : null]),
      group('map', [mapCard(d, total, extra),
        extra > 0 ? notice(h('span', null, h('strong', null, t('chart.extra_lap.title')), ' ', t('chart.extra_lap.text', { nm: nm1(extra) })), { icon: 'sparkles', tone: 'sun' }) : null]),
      group('rest', [d.family_nm !== null && d.family_nm !== undefined ? familyCard(Number(d.family_nm)) : null, portsCard(d), weeksCard(d)]))
  }

  function nextLine(d: ChartData): HTMLElement {
    if (d.next_port) {
      return h('p', { class: 'sc-summary__next' },
        t('chart.next_port', { port: d.next_port.name, nm: nm1(Number(d.next_port.nm_to)) }))
    }
    return h('p', { class: 'sc-summary__next' }, t('chart.arrived'))
  }

  void load()
}

function familyCard(nm: number): HTMLElement {
  return card({ tone: 'sun', icon: 'heart', title: t('chart.family_nm', { nm: nm1(nm) }), level: 2 },
    h('p', { class: 'card__text' }, nm > 0 ? t('chart.family_hint') : t('chart.family_none')))
}

function portsCard(d: ChartData): HTMLElement {
  const total = Number(d.route_total_nm)
  const sorted = [...d.ports].sort((a, b) => a.seq - b.seq)
  const last = sorted[sorted.length - 1]
  return h('section', { class: 'stack stack--sm', 'aria-labelledby': 'sc-ports-h' },
    h('div', { class: 'section-title' }, h('h2', { id: 'sc-ports-h' }, t('chart.ports.title')), h('span', { class: 'caption' }, t('chart.ports.total', { nm: nm1(total) }))),
    h('ol', { class: 'list sc-ports' }, sorted.map(p => {
      const isFinish = p.seq === last.seq
      const meta = p.reached ? t('chart.ports.reached') : t('chart.ports.to_go', { nm: nm1(Math.max(0, p.cumulative_nm - Number(d.nm_total))) })
      return h('li', { class: 'list__item sc-port' },
        h('span', { class: ['sc-port__dot', p.reached ? 'is-reached' : ''], 'aria-hidden': 'true' }),
        h('span', { class: 'list__label' }, p.name, isFinish ? h('span', { class: 'caption sc-port__sub' }, t('chart.ports.start')) : null),
        h('span', { class: ['chip', p.reached ? 'chip--kelp' : 'chip--muted'] }, meta))
    })))
}

function weeksCard(d: ChartData): HTMLElement | null {
  if (!d.week_progress.length) return null
  return h('section', { class: 'stack stack--sm', 'aria-labelledby': 'sc-weeks-h' },
    h('div', { class: 'section-title' }, h('h2', { id: 'sc-weeks-h' }, t('chart.weeks.title'))),
    h('ul', { class: 'list' }, d.week_progress.map(w =>
      h('li', { class: 'list__item' },
        h('span', { class: 'list__label' }, w.label),
        h('span', { class: 'num' }, t('chart.weeks.added', { nm: nm1(Number(w.nm_added)) }))))))
}

// ── The map ─────────────────────────────────────────────────────────────────

const FS = 13 // label size in screen px; everything in a marker is drawn in px and scaled by u

function sideOf(p: ChartPort, cx: number, cy: number, hint?: [Side, number?, number?]): [Side, number, number] {
  if (hint) return [hint[0], hint[1] ?? 0, hint[2] ?? 0]
  const dx = p.x - cx, dy = p.y - cy
  return [Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'r' : 'l') : (dy > 0 ? 'b' : 't'), 0, 0]
}

function mapCard(d: ChartData, total: number, extra: number): HTMLElement {
  const key = d.tour!.key
  const ports = [...d.ports].sort((a, b) => a.seq - b.seq)
  const route = buildRoute(key, ports)
  const s = route.samples
  const xs = s.map(p => p.x), ys = s.map(p => p.y)
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys)
  const center = { x: (x0 + x1) / 2, y: (y0 + y1) / 2 }
  const margin = 56
  let u = (x1 - x0 + 2 * margin) / 358
  const labels = ports.map(p => {
    const [side, dx, dy] = sideOf(p, center.x, center.y, route.labelHints[p.seq])
    const w = p.name.length * 7.6
    return { p, side, dx, dy, w }
  })
  const lastSeq = ports[ports.length - 1].seq
  // Make room for the labels so none is cut off.
  for (const l of labels) {
    const reach = 22 + l.w
    if (l.side === 'r') x1 = Math.max(x1, l.p.x + (reach + l.dx) * u)
    if (l.side === 'l') x0 = Math.min(x0, l.p.x - (reach - l.dx) * u)
    y1 = Math.max(y1, l.p.y + (l.dy + 12) * u)
    if (l.side === 't') y0 = Math.min(y0, l.p.y - 30 * u)
    if (l.side === 'b') y1 = Math.max(y1, l.p.y + 34 * u)
  }
  x0 -= margin; x1 += margin; y0 -= margin; y1 += margin
  // Keep the picture a friendly shape on a phone: not too tall, not too flat.
  let w = x1 - x0, hgt = y1 - y0
  if (w / hgt < 0.78) { const nw = hgt * 0.78; x0 -= (nw - w) / 2; w = nw }
  if (w / hgt > 1.5) { const nh = w / 1.5; y0 -= (nh - hgt) / 2; hgt = nh }
  u = w / 358

  const boatNm = extra > 0 ? extra % total : Math.min(Number(d.nm_total), total)
  const boat = positionAt(s, boatNm)
  const sailed = sailedPath(s, extra > 0 ? total : boatNm)
  const label = t('chart.map.label', { tour: d.tour!.name, nm: nm1(Number(d.nm_total)), total: nm1(total) })

  const marker = (p: ChartPort, l: typeof labels[number]): string => {
    const finish = p.seq === lastSeq
    const [lx, ly, anchor] = l.side === 'r' ? [14 + l.dx, 4.5 + l.dy, 'start'] : l.side === 'l' ? [-14 + l.dx, 4.5 + l.dy, 'end'] : l.side === 't' ? [l.dx, -15 + l.dy, 'middle'] : [l.dx, 28 + l.dy, 'middle']
    const dot = finish
      ? `<g class="sc__flag ${p.reached ? 'is-reached' : ''}"><path d="M0 0V-22" stroke="#0b1f3a" stroke-width="2.4" stroke-linecap="round"/><path d="M1 -22h15l-4 5 4 5H1z" fill="${p.reached ? '#facc15' : '#fff'}" stroke="#0b1f3a" stroke-width="1.8" stroke-linejoin="round"/><circle r="4.5" fill="#0b1f3a"/></g>`
      : `<circle class="sc__port ${p.reached ? 'is-reached' : ''}" r="8" fill="${p.reached ? '#facc15' : '#fff'}" stroke="#0b1f3a" stroke-width="2.6"/>${p.reached ? '<path d="M-3.6 .2l2.5 2.6 4.8-5.2" fill="none" stroke="#0b1f3a" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>' : ''}`
    return `<g transform="translate(${p.x} ${p.y}) scale(${u.toFixed(3)})">${dot}<text class="sc__label" x="${lx}" y="${ly}" text-anchor="${anchor}" font-size="${FS}">${escape(p.name)}</text></g>`
  }

  const boatSvg = `<g class="sc__boat" transform="translate(${boat.x.toFixed(1)} ${boat.y.toFixed(1)}) scale(${u.toFixed(3)})" aria-hidden="true">
    <circle class="sc__pulse" r="30" fill="#facc15" opacity=".38"/>
    <g transform="translate(0 -6)">
      <path d="M-21 8h42l-8 11h-26z" fill="#0b1f3a"/>
      <path d="M0 -28V8" stroke="#0b1f3a" stroke-width="2.4" stroke-linecap="round"/>
      <path d="M2.5 -26 20 5H2.5z" fill="#fff" stroke="#0b1f3a" stroke-width="1.8" stroke-linejoin="round"/>
      <path d="M-2.5 -20 -15 5h12.5z" fill="#facc15" stroke="#0b1f3a" stroke-width="1.8" stroke-linejoin="round"/>
    </g>
    <path d="M-26 22q6.5-4 13 0t13 0 13 0" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" opacity=".9"/>
  </g>`

  const northX = x1 - margin * 0.9, northY = y0 + margin * 1.1
  const north = `<g transform="translate(${northX.toFixed(1)} ${northY.toFixed(1)}) scale(${u.toFixed(3)})" opacity=".75" aria-hidden="true"><circle r="15" fill="#fff" opacity=".7"/><path d="M0 -12 4.5 3H-4.5z" fill="#0b1f3a"/><path d="M0 12-4.5-3H4.5z" fill="#95c6ea"/></g>`

  const svg = `<svg class="sc__svg" viewBox="${x0.toFixed(1)} ${y0.toFixed(1)} ${w.toFixed(1)} ${hgt.toFixed(1)}" role="img" aria-label="${escape(label)}" focusable="false">
    <defs>
      <linearGradient id="sc-sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d6ebf8"/><stop offset="1" stop-color="#b3d8f0"/></linearGradient>
      <pattern id="sc-waves" width="${(46 * u).toFixed(1)}" height="${(30 * u).toFixed(1)}" patternUnits="userSpaceOnUse"><path d="M${(4 * u).toFixed(1)} ${(15 * u).toFixed(1)}q${(6 * u).toFixed(1)} ${(-5 * u).toFixed(1)} ${(12 * u).toFixed(1)} 0t${(12 * u).toFixed(1)} 0" fill="none" stroke="#fff" stroke-width="${(1.6 * u).toFixed(1)}" stroke-linecap="round" opacity=".7"/></pattern>
    </defs>
    <rect x="${x0 - 400}" y="${y0 - 400}" width="${w + 800}" height="${hgt + 800}" fill="url(#sc-sea)"/>
    <rect x="${x0 - 400}" y="${y0 - 400}" width="${w + 800}" height="${hgt + 800}" fill="url(#sc-waves)"/>
    ${route.land.map(pth => `<path d="${pth}" fill="none" stroke="#f6fbff" stroke-width="${(18 * u).toFixed(1)}" stroke-linejoin="round" opacity=".7"/>`).join('')}
    ${route.land.map(pth => `<path d="${pth}" fill="#f1e7cc" stroke="#cdbd8f" stroke-width="${(2.2 * u).toFixed(1)}" stroke-linejoin="round"/>`).join('')}
    <path d="${fullPath(s)}" fill="none" stroke="#0b1f3a" stroke-opacity=".5" stroke-width="${(3.6 * u).toFixed(1)}" stroke-linecap="round" stroke-dasharray="${(0.1 * u).toFixed(2)} ${(10 * u).toFixed(1)}"/>
    ${sailed ? `<path d="${sailed}" fill="none" stroke="#fff" stroke-width="${(9 * u).toFixed(1)}" stroke-linecap="round" stroke-linejoin="round" opacity=".85"/><path class="sc__sailed" pathLength="1" d="${sailed}" fill="none" stroke="#1a56db" stroke-width="${(5.5 * u).toFixed(1)}" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
    ${labels.map(l => marker(l.p, l)).join('')}
    ${north}
    ${boatSvg}
  </svg>`

  const el = h('div', { class: 'sc' }, raw(svg),
    h('p', { class: 'sc__caption' }, h('span', { class: 'sc__key sc__key--boat', 'aria-hidden': 'true' }), t('chart.map.boat'),
      ' · ', t('chart.club.progress', { nm: nm1(Number(d.nm_total)), total: nm1(total) })))
  requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add('is-in')))
  return el
}
