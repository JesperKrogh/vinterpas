// Avatars: a fixed set of 12 friendly maritime characters (spec 2.3: "avatar
// fra et fast sæt"). Drawn as inline SVG, 64×64 on a coloured roundel, so
// they work offline and never need uploads (no photos of children).

import { h, raw, uniqueId } from '../dom'
import { t, tOr } from '../i18n'

export const AVATAR_KEYS = [
  'opti-blue', 'opti-red', 'seal', 'gull', 'crab', 'fish',
  'whale', 'anchor', 'star', 'lighthouse', 'sailboat', 'turtle',
] as const
export type AvatarKey = (typeof AVATAR_KEYS)[number]

const N = '#0b1f3a' // navy line colour
const eye = (x: number, y: number, r = 2.6) =>
  `<circle cx="${x}" cy="${y}" r="${r}" fill="${N}"/><circle cx="${x + r * 0.35}" cy="${y - r * 0.35}" r="${r * 0.35}" fill="#fff"/>`
const sea = (fill: string, y = 46) =>
  `<path d="M0 ${y}q8-4 16 0t16 0 16 0 16 0V64H0z" fill="${fill}"/>`

const opti = (bg: string, sail: string, water: string) => `
  <rect width="64" height="64" fill="${bg}"/>
  ${sea(water, 45)}
  <path d="M30 12v32" stroke="${N}" stroke-width="2.4" stroke-linecap="round"/>
  <path d="M31.5 14 47 19.5 44.5 40H31.5z" fill="${sail}"/>
  <path d="M31.5 40 46.5 19.5" stroke="#fff" stroke-width="1.4" opacity=".75"/>
  <path d="M14 42h36l-4 7H18z" fill="${N}"/>
  <circle cx="24" cy="36" r="3.2" fill="#fcd9b6"/><path d="M21 41q3-4 6 0" fill="#facc15"/>`

const ART: Record<AvatarKey, string> = {
  'opti-blue': opti('#dbeafe', '#1a56db', '#93c5fd'),
  'opti-red': opti('#ffe4dc', '#ef6c4a', '#fdba9f'),
  seal: `
    <rect width="64" height="64" fill="#dcefff"/>
    ${sea('#b9dcf2', 50)}
    <ellipse cx="32" cy="38" rx="19" ry="17" fill="#8a9bb0"/>
    <ellipse cx="32" cy="45" rx="10" ry="6.5" fill="#c9d4e1"/>
    ${eye(24.5, 34, 3)}${eye(39.5, 34, 3)}
    <ellipse cx="32" cy="41.5" rx="3" ry="2.1" fill="${N}"/>
    <path d="M29 45q3 2.4 6 0" fill="none" stroke="${N}" stroke-width="1.6" stroke-linecap="round"/>
    <path d="M22 43h-7M22 46l-6 2M42 43h7M42 46l6 2" stroke="${N}" stroke-width="1.1" stroke-linecap="round" opacity=".55"/>
    <circle cx="20" cy="40" r="2.4" fill="#f9a8b8" opacity=".55"/><circle cx="44" cy="40" r="2.4" fill="#f9a8b8" opacity=".55"/>`,
  gull: `
    <rect width="64" height="64" fill="#e0f2fe"/>
    <ellipse cx="17" cy="47" rx="9" ry="6" fill="#94a3b8" transform="rotate(-20 17 47)"/>
    <ellipse cx="47" cy="47" rx="9" ry="6" fill="#94a3b8" transform="rotate(20 47 47)"/>
    <ellipse cx="32" cy="50" rx="13" ry="11" fill="#fff" stroke="#cbd5e1" stroke-width="1.5"/>
    <circle cx="32" cy="29" r="14" fill="#fff" stroke="#cbd5e1" stroke-width="1.5"/>
    ${eye(26.5, 27, 2.6)}${eye(37.5, 27, 2.6)}
    <path d="M27 32.5h10l-5 8z" fill="#facc15" stroke="#eab308" stroke-width="1" stroke-linejoin="round"/>
    <circle cx="33" cy="36" r="1.2" fill="#ef6c4a"/>`,
  crab: `
    <rect width="64" height="64" fill="#fff1e6"/>
    ${sea('#fde2cf', 52)}
    <path d="M26 32 23 21M38 32l3-11" stroke="#ef6c4a" stroke-width="2.6" stroke-linecap="round"/>
    <circle cx="23" cy="19" r="4.6" fill="#fff" stroke="#ef6c4a" stroke-width="1.6"/><circle cx="23.6" cy="19.6" r="2" fill="${N}"/>
    <circle cx="41" cy="19" r="4.6" fill="#fff" stroke="#ef6c4a" stroke-width="1.6"/><circle cx="40.4" cy="19.6" r="2" fill="${N}"/>
    <path d="M17 38 9 31M47 38l8-7M18 44l-8 4M46 44l8 4" stroke="#ef6c4a" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M4 26a6 6 0 1 1 10 4l-4-3z" fill="#f2734a"/><path d="M60 26a6 6 0 1 0-10 4l4-3z" fill="#f2734a"/>
    <ellipse cx="32" cy="40" rx="16" ry="11" fill="#f2734a"/>
    <path d="M27 42q5 4 10 0" fill="none" stroke="${N}" stroke-width="1.8" stroke-linecap="round"/>
    <circle cx="24" cy="39" r="2" fill="#fbb4a0"/><circle cx="40" cy="39" r="2" fill="#fbb4a0"/>`,
  fish: `
    <rect width="64" height="64" fill="#dff7f3"/>
    <circle cx="50" cy="16" r="2.4" fill="none" stroke="#5eead4" stroke-width="1.4"/><circle cx="55" cy="10" r="1.6" fill="none" stroke="#5eead4" stroke-width="1.2"/>
    <path d="M44 34 57 24v20z" fill="#0d9488" stroke-linejoin="round"/>
    <ellipse cx="29" cy="34" rx="18" ry="12.5" fill="#14b8a6"/>
    <path d="M30 22q6 5 0 12M38 24q5 5 0 10" fill="none" stroke="#5eead4" stroke-width="2" stroke-linecap="round"/>
    <path d="M26 46q4 6 9 3" fill="#0d9488"/>
    <circle cx="20" cy="31" r="4.6" fill="#fff"/><circle cx="19.2" cy="31.4" r="2.4" fill="${N}"/>
    <path d="M14 38q3 2.4 6 1" fill="none" stroke="${N}" stroke-width="1.6" stroke-linecap="round"/>`,
  whale: `
    <rect width="64" height="64" fill="#dbeafe"/>
    <path d="M27 21q-1-7 4-10M27 21q-5-5-10-4M27 21q4-4 9-3" fill="none" stroke="#5ea7dc" stroke-width="2.2" stroke-linecap="round"/>
    ${sea('#93c5fd', 50)}
    <path d="M8 38q0-14 20-14 16 0 22 12l6-6v15l-6-3q-6 10-22 10Q8 52 8 38z" fill="#2f86c6"/>
    <path d="M12 42q4 8 16 8 12 0 18-6-10 3-18 2-10-1-16-4z" fill="#c4e0f4"/>
    ${eye(20, 36, 2.6)}
    <path d="M14 43q4 2 7 0" fill="none" stroke="${N}" stroke-width="1.5" stroke-linecap="round"/>
    <circle cx="25" cy="40" r="2.2" fill="#f9a8b8" opacity=".6"/>`,
  anchor: `
    <rect width="64" height="64" fill="#fef3c7"/>
    <circle cx="32" cy="15" r="5" fill="none" stroke="${N}" stroke-width="3.4"/>
    <path d="M32 20v32M22 28h20" stroke="${N}" stroke-width="3.6" stroke-linecap="round"/>
    <path d="M14 38q2 15 18 15t18-15" fill="none" stroke="${N}" stroke-width="3.6" stroke-linecap="round"/>
    <path d="m10 41 4-5 4 5M46 41l4-5 4 5" fill="none" stroke="${N}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="32" cy="15" r="2" fill="#facc15"/>`,
  star: `
    <rect width="64" height="64" fill="#fde8ef"/>
    ${sea('#f9c6d4', 52)}
    <path d="M32 8.5c2 0 3 1.6 4 4.5l3 9 9.5.3c3 .1 4.6.8 5.2 2.6.6 1.8-.4 3.2-2.8 5l-7.6 5.8 2.8 9.2c.9 2.9.8 4.6-.7 5.7-1.6 1.1-3.2.6-5.7-1.1L32 44l-8 5.5c-2.5 1.7-4.1 2.2-5.7 1.1-1.5-1.1-1.6-2.8-.7-5.7l2.8-9.2-7.6-5.8c-2.4-1.8-3.4-3.2-2.8-5 .6-1.8 2.2-2.5 5.2-2.6l9.5-.3 3-9c1-2.9 2-4.5 4-4.5z" fill="#fb923c" stroke="#f97316" stroke-width="1.2" stroke-linejoin="round"/>
    ${eye(27.5, 28, 2.4)}${eye(36.5, 28, 2.4)}
    <path d="M28.5 33.5q3.5 3 7 0" fill="none" stroke="${N}" stroke-width="1.7" stroke-linecap="round"/>
    <circle cx="25" cy="32" r="1.8" fill="#fde68a"/><circle cx="39" cy="32" r="1.8" fill="#fde68a"/>`,
  lighthouse: `
    <rect width="64" height="64" fill="#e0e7ff"/>
    <path d="M38 17 62 9v16zM26 17 2 9v16z" fill="#fde68a" opacity=".65"/>
    <path d="M23 15 32 7l9 8z" fill="${N}"/>
    <rect x="25" y="15" width="14" height="8" rx="1.5" fill="#facc15" stroke="${N}" stroke-width="2"/>
    <path d="M26 24h12l3.5 28h-19z" fill="#fff" stroke="${N}" stroke-width="2" stroke-linejoin="round"/>
    <path d="M25.3 31h13.4l1 7H24.4zM23.6 44h16.8l.9 6H22.8z" fill="#ef6c4a"/>
    <path d="M30 52v-7h4v7" fill="${N}"/>
    ${sea('#a5b4fc', 52)}`,
  sailboat: `
    <rect width="64" height="64" fill="#e0f2fe"/>
    ${sea('#7dd3fc', 46)}
    <path d="M33 9v35" stroke="${N}" stroke-width="2.4" stroke-linecap="round"/>
    <path d="M35 11 51 42H35z" fill="#fff" stroke="#94a3b8" stroke-width="1.2" stroke-linejoin="round"/>
    <path d="M31 16 17 42h14z" fill="#facc15" stroke="#eab308" stroke-width="1.2" stroke-linejoin="round"/>
    <path d="M12 44h40l-6 8H18z" fill="${N}"/>
    <path d="M14 47h36" stroke="#1a56db" stroke-width="2"/>`,
  turtle: `
    <rect width="64" height="64" fill="#dcfce7"/>
    ${sea('#bbf7d0', 52)}
    <ellipse cx="17" cy="45" rx="5" ry="3.4" fill="#86d9a5"/><ellipse cx="43" cy="45" rx="5" ry="3.4" fill="#86d9a5"/>
    <circle cx="50" cy="34" r="8" fill="#86d9a5"/>
    ${eye(52, 32, 2.2)}
    <path d="M50 38q2.4 1.4 4.6-.4" fill="none" stroke="${N}" stroke-width="1.5" stroke-linecap="round"/>
    <path d="M10 42q0-20 20-20t20 20z" fill="#22a06b"/>
    <path d="M18 42l4-10h16l4 10M22 32l8-9 8 9M30 23v19" fill="none" stroke="#15803d" stroke-width="1.8" stroke-linejoin="round"/>
    <path d="M8 42h44" stroke="#15803d" stroke-width="3" stroke-linecap="round"/>`,
}

export function isAvatarKey(key: unknown): key is AvatarKey {
  return typeof key === 'string' && (AVATAR_KEYS as readonly string[]).includes(key)
}

/** The avatar's display name ("Sæl", "Seal"). */
export function avatarName(key: string): string {
  return tOr(`common.avatar.${key}`, key)
}

function avatarSvg(key: string): string {
  const k: AvatarKey = isAvatarKey(key) ? key : 'sailboat'
  const clip = uniqueId('av')
  return `<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false"><defs><clipPath id="${clip}"><circle cx="32" cy="32" r="32"/></clipPath></defs><g clip-path="url(#${clip})">${ART[k]}</g></svg>`
}

export interface AvatarOptions {
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl'
  /** Accessible name, usually the nickname. Omit when a visible name is next to it. */
  label?: string
  /** Small "trained this week" dot (family row on Home). */
  dot?: boolean
  ring?: boolean
}

export function avatar(key: string, o: AvatarOptions = {}): HTMLElement {
  const el = h('span', {
    class: ['avatar', o.size && o.size !== 'md' ? `avatar--${o.size}` : '', o.ring ? 'avatar--ring' : ''],
    role: o.label ? 'img' : undefined,
    'aria-label': o.label,
    'aria-hidden': o.label ? undefined : 'true',
  }, raw(avatarSvg(key)))
  if (o.dot) el.appendChild(h('span', { class: 'avatar__dot', 'aria-hidden': 'true' }))
  return el
}

export interface AvatarToggleOptions {
  key: string
  name: string
  pressed: boolean
  onChange?: (pressed: boolean) => void
}

/** A participant toggle ("Hvem var med?"): avatar + name, aria-pressed. */
export function avatarToggle(o: AvatarToggleOptions): HTMLButtonElement {
  const btn = h('button', { class: 'avatar-toggle', type: 'button', 'aria-pressed': String(o.pressed) },
    avatar(o.key, { size: 'lg' }), h('span', null, o.name))
  btn.addEventListener('click', () => {
    const next = btn.getAttribute('aria-pressed') !== 'true'
    btn.setAttribute('aria-pressed', String(next))
    o.onChange?.(next)
  })
  return btn
}

/** Pick one of the 12 avatars (radiogroup with arrow-key support). */
export function avatarPicker(value: string | null, onChange: (key: AvatarKey) => void, labelledBy?: string): HTMLElement {
  const group = h('div', { class: 'avatar-picker', role: 'radiogroup', 'aria-labelledby': labelledBy, 'aria-label': labelledBy ? undefined : t('common.avatar.pick') })
  const buttons: HTMLButtonElement[] = []
  const select = (i: number, focus: boolean) => {
    buttons.forEach((b, j) => {
      b.setAttribute('aria-checked', String(i === j))
      b.tabIndex = i === j ? 0 : -1
    })
    if (focus) buttons[i].focus()
    onChange(AVATAR_KEYS[i])
  }
  AVATAR_KEYS.forEach((key, i) => {
    const b = h('button', { type: 'button', role: 'radio', 'aria-checked': String(key === value), 'aria-label': avatarName(key), tabindex: key === value || (!value && i === 0) ? '0' : '-1', onClick: () => select(i, false) },
      avatar(key, { size: 'lg' }))
    b.addEventListener('keydown', (ev: KeyboardEvent) => {
      const delta = ev.key === 'ArrowRight' || ev.key === 'ArrowDown' ? 1 : ev.key === 'ArrowLeft' || ev.key === 'ArrowUp' ? -1 : 0
      if (!delta) return
      ev.preventDefault()
      select((i + delta + AVATAR_KEYS.length) % AVATAR_KEYS.length, true)
    })
    buttons.push(b)
    group.appendChild(b)
  })
  return group
}
