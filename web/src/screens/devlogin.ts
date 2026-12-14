// /dev/login (local/test with AUTH_MODE=dev, or the test site behind an admin login): one tap logs in as a seed
// persona (contract §7). Also shows the environment and the (fake) time,
// so a tester always knows what they are looking at.

import { reauthAsAdmin, setAdminMode } from '../adminMode'
import './dev.css'
import { h, icon } from '../dom'
import { formatDate, formatTime, t, tOr } from '../i18n'
import { ApiError, get, logout, post, safeRedirect } from '../api'
import { now } from '../clock'
import { getMe } from '../state'
import { avatar, isAvatarKey } from '../ui/avatar'
import { button, withLoading } from '../ui/button'
import { card } from '../ui/card'
import { emptyState } from '../ui/states'
import { toast } from '../ui/toast'

interface Persona {
  key: string
  name?: string
  first_name?: string
  nickname?: string
  label?: string
  kind?: string
  role?: string
  avatar_key?: string
  description?: string
  /** i18n key, e.g. dev.persona.parent_anna (GET /dev/login-as) */
  description_key?: string
  roles?: string[]
}

/** The personas from contract §7 — used if the API doesn't list them. */
const KNOWN = ['parent-anna', 'parent-bo', 'child-ida', 'child-noah', 'child-solo-ella', 'parent-solo',
  'youth-in-family', 'youth-alone', 'parent-karen', 'parent-paused', 'parent-new', 'trainer-tom', 'admin-alice']

const DEFAULT_AVATAR: Record<string, string> = {
  'parent-anna': 'gull', 'parent-bo': 'whale', 'child-ida': 'seal', 'child-noah': 'opti-blue',
  'child-solo-ella': 'star', 'parent-solo': 'lighthouse', 'youth-in-family': 'sailboat',
  'youth-alone': 'fish', 'parent-karen': 'gull', 'parent-paused': 'turtle', 'parent-new': 'opti-red', 'trainer-tom': 'anchor', 'admin-alice': 'crab',
}

type Group = 'guardian' | 'child' | 'youth' | 'staff'
const GROUPS: Group[] = ['guardian', 'child', 'youth', 'staff']

function groupOf(p: Persona): Group {
  const k = (p.kind || p.role || p.key).toLowerCase()
  if (k.startsWith('child')) return 'child'
  if (k.startsWith('youth')) return 'youth'
  if (k.startsWith('trainer') || k.startsWith('admin')) return 'staff'
  return 'guardian'
}

function displayName(p: Persona): string {
  return p.name || p.first_name || p.nickname || p.label || p.key
}

function kindOf(p: Persona): string {
  return p.kind || p.role || p.key.split('-')[0].replace('parent', 'guardian')
}

function description(p: Persona): string {
  if (p.description) return p.description
  const key = p.description_key || `dev.persona.${p.key.replace(/-/g, '_')}`
  return tOr(key, tOr(`dev.kind.${kindOf(p)}`, ''))
}

async function loadPersonas(): Promise<Persona[]> {
  const normalise = (data: unknown): Persona[] => {
    const list = Array.isArray(data) ? data : (data as { personas?: unknown })?.personas
    if (!Array.isArray(list)) return []
    return list.map(item => (typeof item === 'string' ? { key: item } : item as Persona)).filter(p => p && typeof p.key === 'string')
  }
  for (const path of ['/dev/login-as', '/dev/personas']) {
    try {
      const list = normalise(await get(path, undefined, { allow401: true }))
      if (list.length) return list
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 405)) continue
      throw err
    }
  }
  return KNOWN.map(key => ({ key }))
}

function personaRow(p: Persona): HTMLElement {
  const name = displayName(p)
  const desc = description(p)
  const key = isAvatarKey(p.avatar_key) ? p.avatar_key : (DEFAULT_AVATAR[p.key] ?? 'sailboat')
  const btn = h('button', { class: 'persona', type: 'button', dataset: { persona: p.key } },
    avatar(key, { size: 'lg' }),
    h('span', { class: 'persona__text' },
      h('span', { class: 'persona__name' }, name, ' ', h('span', { class: 'chip chip--muted persona__kind' }, tOr(`dev.kind.${kindOf(p)}`, kindOf(p)))),
      desc ? h('span', { class: 'persona__desc' }, desc) : null,
      h('code', { class: 'persona__key' }, p.key)),
    h('span', { class: 'persona__go', 'aria-hidden': 'true' }, icon('arrowRight')))
  btn.setAttribute('aria-label', t('dev.login.as', { name }))
  btn.addEventListener('click', () => {
    void withLoading(btn, async () => {
      try {
        const next = new URLSearchParams(location.search).get('next') || '/'
        const res = await post<{ redirect?: string }>('/dev/login-as', { persona: p.key, next }, { allow401: true })
        try { setAdminMode(false); sessionStorage.removeItem('vp_next'); localStorage.removeItem('vp_me') } catch { /* ignore */ }
        // Full reload: new cookies, fresh /api/me, clean state.
        location.assign(safeRedirect(res?.redirect ?? next))
      } catch (err) {
        toast(t(err instanceof ApiError && err.isNetwork ? 'common.error.offline' : 'dev.login.failed'), { tone: 'info' })
      }
    })
  })
  return btn
}

function envCard(): HTMLElement {
  const me = getMe()
  const when = `${formatDate(now().toISOString(), 'long')} ${formatTime(now().toISOString())}`
  const rows: [string, string][] = [
    [t('dev.env.app_env'), String(me.env.app_env)],
    [t('dev.env.auth_mode'), String(me.env.auth_mode)],
    [t('dev.env.time'), me.env.fake_now ? t('dev.env.fake_time', { time: when }) : t('dev.env.real_time_at', { time: when })],
  ]
  if (me.tour) rows.push([t('dev.env.tour'), `${me.tour.name}${me.tour.week ? ` · ${me.tour.week.label}` : ''}`])
  if (me.version) rows.push([t('dev.env.version'), me.version])
  return card({ tone: 'navy', eyebrow: t('dev.env.title'), title: String(me.env.app_env).toUpperCase(), icon: 'settings' },
    h('dl', { class: 'envlist' }, rows.map(([k, v]) => [h('dt', null, k), h('dd', null, v)])))
}

export async function render(root: HTMLElement): Promise<void> {
  const me = getMe()
  root.append(h('div', { class: 'stack stack--lg dev' },
    h('header', { class: 'stack stack--sm' },
      h('p', { class: 'eyebrow' }, t('dev.eyebrow')),
      h('h1', null, t('dev.login.title')),
      h('p', { class: 'muted' }, t('dev.login.intro'))),
    envCard()))
  const wrap = root.firstElementChild as HTMLElement

  if (me.principal.kind !== 'anon') {
    const kind = me.principal.is_admin ? 'admin' : me.principal.is_trainer ? 'trainer' : me.principal.kind
    wrap.append(card({ tone: 'sun', icon: 'user', title: t('dev.login.current', { name: me.principal.first_name || tOr(`dev.kind.${kind}`, kind) }), text: tOr(`dev.kind.${kind}`, kind) },
      h('div', { class: 'row row--wrap' },
        button({ label: t('common.action.go_home'), href: '/', icon: 'home', size: 'sm' }),
        button({ label: t('common.action.logout'), variant: 'secondary', icon: 'logOut', size: 'sm', onClick: () => void logout() }))))
  }

  const mode = me.env.dev_login ?? (me.env.auth_mode === 'dev' ? 'open' : 'off')
  if (mode === 'off') {
    wrap.append(emptyState({ art: 'anchored', title: t('dev.login.disabled_title'), text: t('dev.login.disabled_text'),
      action: button({ label: t('landing.login'), href: '/auth/login?next=/', icon: 'logIn' }) }))
    return
  }
  if (mode === 'admin' && !me.principal.is_admin) {
    if (me.principal.admin_stale) return reauthAsAdmin('/dev/login')  // the admin role just needs renewing
    // Test site with real login: only an admin may switch to a test persona (spec 15).
    wrap.append(emptyState({ art: 'anchored', title: t('dev.login.admin_title'), text: t('dev.login.admin_text'),
      action: me.principal.kind === 'anon' ? button({ label: t('landing.login'), href: '/auth/login?next=/dev/login', icon: 'logIn' }) : undefined }))
    return
  }

  const listHost = h('div', { class: 'stack stack--lg' }, h('div', { class: 'skeleton', style: 'height:280px' }))
  wrap.append(listHost)
  let personas: Persona[]
  try {
    personas = await loadPersonas()
  } catch {
    personas = KNOWN.map(key => ({ key }))
  }
  listHost.replaceChildren(...GROUPS.map(g => {
    const items = personas.filter(p => groupOf(p) === g)
    if (!items.length) return null
    return h('section', { class: 'stack stack--sm', 'aria-labelledby': `pg-${g}` },
      h('h2', { class: 'dev__group', id: `pg-${g}` }, t(`dev.group.${g}`)),
      h('div', { class: 'personas' }, items.map(personaRow)))
  }).filter((x): x is HTMLElement => x !== null))
}
