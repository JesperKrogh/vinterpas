// Badge medals as SVG: a ribbon, a coloured disc and one glyph per badge.
// Unearned badges are drawn as a dashed "?" disc by the screen, never with
// the real glyph, so nothing hints at how to earn them.

import { icons, type IconName } from '../ui/icons'

const GLYPH: Record<string, IconName> = {
  first_session: 'sailboat', julefart: 'star', nytaarsfart: 'sparkles', ven_rundt: 'flag', sjaelland_rundt: 'flag',
  pilot: 'lifeBuoy', stormvejr: 'waves', lang_kurs: 'clock', langtur_3: 'map', comeback: 'refresh',
  med_far_mor: 'users', solosejler: 'user', egen_kurs: 'smartphone', hele_besaetningen: 'users', faelles_3: 'heart',
}

type Tone = 'blue' | 'sun' | 'kelp' | 'navy'
const TONES: Record<Tone, [string, string, string]> = {
  blue: ['#5b8def', '#1a56db', '#ffffff'],
  sun: ['#fde68a', '#facc15', '#0b1f3a'],
  kelp: ['#5eead4', '#0f766e', '#ffffff'],
  navy: ['#3b6ea8', '#132c50', '#facc15'],
}

function toneFor(key: string, family: boolean): Tone {
  if (key.startsWith('havn_')) return 'navy'
  if (key === 'ven_rundt' || key === 'sjaelland_rundt' || key === 'julefart' || key === 'nytaarsfart') return 'sun'
  return family ? 'kelp' : 'blue'
}

let n = 0

/** Trusted SVG markup for one earned badge. */
export function medalSvg(key: string, family: boolean): string {
  const [a, b, glyphColor] = TONES[toneFor(key, family)]
  const g = GLYPH[key] ?? (key.startsWith('havn_') ? 'anchor' : 'award')
  const body = icons[g].replace(/^<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '')
  const id = `mg-${++n}`
  return `<svg viewBox="0 0 100 112" aria-hidden="true" focusable="false">
  <defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs>
  <path d="M30 70 22 108l14-8 8 10 6-36z" fill="#e11d48" opacity=".9"/>
  <path d="M70 70 78 108l-14-8-8 10-6-36z" fill="#be123c" opacity=".9"/>
  <circle cx="50" cy="44" r="40" fill="#0b1f3a"/>
  <circle cx="50" cy="44" r="36" fill="url(#${id})"/>
  <circle cx="50" cy="44" r="30" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="2" stroke-dasharray="2 4" stroke-linecap="round"/>
  <path d="M24 34a30 30 0 0 1 36-18" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="3" stroke-linecap="round"/>
  <g transform="translate(31 25) scale(1.58)" fill="none" stroke="${glyphColor}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${body}</g>
</svg>`
}
