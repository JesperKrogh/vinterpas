// /invite/:token — the link in the invitation e-mail (ADR-005). Explains what this is, then sends
// the visitor to the login. The token is kept for onboarding, which needs it to join the family.

import './family.css'
import { get, loginUrl } from '../api'
import { h, raw } from '../dom'
import { t } from '../i18n'
import { navigate, type Params } from '../router'
import { getMe } from '../state'
import { ART_CALM } from '../ui/art'
import { button } from '../ui/button'
import { langSwitch } from '../ui/langswitch'
import { notice } from '../ui/card'

interface Invite { valid: boolean; email_hint: string | null; coparent?: boolean }

export async function render(root: HTMLElement, params: Params): Promise<void> {
  const token = params.token
  const me = getMe()
  let invite: Invite = { valid: false, email_hint: null }
  try { invite = await get<Invite>(`/api/invite/${encodeURIComponent(token)}`, undefined, { allow401: true }) } catch { /* shown as invalid */ }
  if (invite.valid) sessionStorage.setItem('vp_invite', token)

  // Already logged in: carry on to the welcome flow.
  if (invite.valid && me.principal.kind === 'guardian' && me.needs_onboarding) { navigate('/velkommen', { replace: true }); return }

  const next = invite.valid ? '/velkommen' : '/'
  root.replaceChildren(h('div', { class: 'onb' },
    h('div', { class: 'onb__top' }, h('span'), langSwitch('light')),
    h('div', { class: 'onb__body' },
      h('div', { class: 'onb__art' }, raw(ART_CALM)),
      invite.valid
        ? [
            h('h1', { tabindex: '-1' }, invite.coparent ? t('onboarding.invite.title_coparent') : t('onboarding.invite.title')),
            h('p', { class: 'lead' }, invite.coparent ? t('onboarding.invite.lead_coparent') : t('onboarding.invite.lead')),
            invite.email_hint ? notice(t('onboarding.invite.hint', { email: invite.email_hint }), { icon: 'key' }) : null,
            h('p', { class: 'small muted' }, t('onboarding.invite.how')),
          ]
        : [
            h('h1', { tabindex: '-1' }, t('onboarding.invite.invalid_title')),
            h('p', { class: 'lead' }, t('onboarding.invite.invalid_text')),
          ]),
    h('div', { class: 'onb__foot' }, h('div', { class: 'onb__foot-inner' },
      invite.valid
        ? button({ label: t('common.action.login'), size: 'lg', block: true, icon: 'logIn', href: loginUrl(next), onClick: undefined })
        : button({ label: t('common.action.go_home'), size: 'lg', block: true, variant: 'secondary', href: '/' })))))
  // The login URL is a server route: a full page load, not the router.
  root.querySelector('a[href^="/auth/"]')?.setAttribute('data-reload', '')
}
