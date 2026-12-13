// Boat celebration: a small boat speeds across the waves (spec 4.4).
// Calm joy — no confetti, no sound. `big` (2/2 reached) brings the boat
// home to the middle under a slowly turning sun with twinkling sparkles.
// With prefers-reduced-motion the boat simply appears; nothing moves.
// Tap anywhere (or press any key) to dismiss early.

import { h, raw, reducedMotion } from '../dom'

export interface CelebrateOptions {
  title: string
  text?: string
  big?: boolean
  /** ms before it closes by itself (default 2800, big 3800) */
  duration?: number
}

const SCENE = (big: boolean) => `<svg class="celebrate__scene" viewBox="0 0 360 220" aria-hidden="true" focusable="false">
  <defs>
    <linearGradient id="cb-sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5ea7dc"/><stop offset="1" stop-color="#1d5f99"/></linearGradient>
    <radialGradient id="cb-glow" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fde68a" stop-opacity=".9"/><stop offset="1" stop-color="#facc15" stop-opacity="0"/></radialGradient>
  </defs>
  ${big ? `<g transform="translate(180 92)"><circle r="86" fill="url(#cb-glow)"/>
    <g class="celebrate__rays" fill="#facc15" opacity=".35">${Array.from({ length: 12 }, (_, i) => `<path d="M-5 -62 0 -92 5 -62z" transform="rotate(${i * 30})"/>`).join('')}</g>
    <circle r="40" fill="#facc15"/></g>
    <g fill="#fff">${[[60, 40], [300, 52], [96, 110], [272, 128], [40, 150], [326, 18]].map(([x, y]) => `<path class="celebrate__spark" d="M${x} ${y - 7}l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/>`).join('')}</g>` : ''}
  <g class="celebrate__wave celebrate__wave--back"><path d="M-80 160q20-10 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0V220H-80z" fill="#2f86c6" opacity=".55"/></g>
  <g class="celebrate__boat" style="--sail-dur:${big ? '3.2s' : '2.6s'}">
    <g transform="translate(150 70)">
      <g class="celebrate__wakes" transform="translate(-8 86)">
        <path class="celebrate__wake" d="M0 0h-46" stroke="#e3f0fa" stroke-width="4" stroke-linecap="round"/>
        <path class="celebrate__wake" d="M-4 -9h-34" stroke="#e3f0fa" stroke-width="3" stroke-linecap="round"/>
        <path class="celebrate__wake" d="M-4 9h-30" stroke="#e3f0fa" stroke-width="3" stroke-linecap="round"/>
      </g>
      <g class="celebrate__hull">
        <path d="M30 0v76" stroke="#fff" stroke-width="3.4" stroke-linecap="round"/>
        <path d="M34 4 70 72H34z" fill="#fff"/>
        <path d="M26 16 0 72h26z" fill="#facc15"/>
        <path d="M-8 78h80l-10 14H2z" fill="#0b1f3a" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>
        <path d="M-2 84h68" stroke="#3b82f6" stroke-width="3"/>
        <path d="M70 6l12 4-12 4z" fill="#facc15"/>
      </g>
    </g>
  </g>
  <g class="celebrate__wave"><path d="M-80 176q20-10 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0V220H-80z" fill="url(#cb-sea)"/>
  <path d="M-80 176q20-10 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0 40 0" fill="none" stroke="#c4e0f4" stroke-width="2.5" opacity=".8"/></g>
</svg>`

/** Show the celebration overlay. Resolves when it has closed. */
export function celebrate(o: CelebrateOptions): Promise<void> {
  return new Promise(resolve => {
    const big = Boolean(o.big)
    const reduced = reducedMotion()
    const overlay = h('div', { class: ['celebrate', big ? 'celebrate--big' : ''], role: 'alertdialog', 'aria-modal': 'true', 'aria-live': 'assertive', 'aria-label': o.title, tabindex: '-1' },
      h('div', { class: 'celebrate__stage' },
        raw(SCENE(big)),
        h('h2', { class: 'celebrate__title' }, o.title),
        o.text ? h('p', { class: 'celebrate__text' }, o.text) : null))
    const boat = overlay.querySelector<SVGGElement>('.celebrate__boat')
    if (reduced && boat) boat.style.transform = 'none'

    let done = false
    const finish = () => {
      if (done) return
      done = true
      document.removeEventListener('keydown', finish, true)
      overlay.classList.add('is-leaving')
      window.setTimeout(() => { overlay.remove(); resolve() }, 380)
    }
    overlay.addEventListener('click', finish)
    document.addEventListener('keydown', finish, true)
    document.body.appendChild(overlay)
    overlay.focus({ preventScroll: true })
    window.setTimeout(finish, o.duration ?? (big ? 3800 : 2800))
  })
}
