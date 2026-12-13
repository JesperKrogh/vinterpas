// Welcome (spec 4.1): four steps with dots — what this is, privacy, the family's pledge, children and
// participants — and, only when the tour has crews, the crew message at the end.
// Nothing is saved until the last step; then the family, its sailors and the pledge are created together.
// A co-parent invitation (ADR-005) first shows whose family it is and who invited, and only joins the
// family when the guardian confirms; they can start their own family instead.

import './family.css'
import { ApiError, get, post } from '../api'
import { h, icon, raw } from '../dom'
import { getLocale, t, tOr, weekdayName } from '../i18n'
import { navigate } from '../router'
import { loadMe } from '../state'
import { avatar } from '../ui/avatar'
import { ART_CALM, ART_BUOY } from '../ui/art'
import { button, withLoading } from '../ui/button'
import { notice } from '../ui/card'
import { langSwitch } from '../ui/langswitch'
import { openParticipantForm, type NewParticipant } from './participantForm'

interface OnboardingInfo {
  has_family: boolean
  privacy_version: string
  invitation: { coparent: boolean } | null
  tour: { name: string; start_date: string; invite_only: boolean } | null
}

interface InviteInfo { coparent: boolean; family_name: string | null; inviter: string | null }

interface Anchor { dow: number; text: string }

export async function render(root: HTMLElement): Promise<void> {
  const info = await get<OnboardingInfo>('/api/onboarding')
  if (info.has_family) { navigate('/', { replace: true }); return }
  let token = sessionStorage.getItem('vp_invite') || undefined
  let invite: InviteInfo | null = null
  let inviteError: string | null = null
  if (token) {
    try {
      invite = await post<InviteInfo>('/api/onboarding/invite', { invite_token: token })
    } catch (e) {
      // A link for another address or an expired one: say so, and carry on without it.
      inviteError = e instanceof ApiError ? e.messageKey : 'common.error.generic'
      token = undefined
      sessionStorage.removeItem('vp_invite')
    }
  }
  let coparent = Boolean(invite?.coparent)

  // The steps: a co-parent joining an existing family only needs 1 and 2.
  const stepsFor = (joining: boolean) => joining ? ['intro', 'privacy'] as const : ['intro', 'privacy', 'pledge', 'people'] as const
  let steps: readonly string[] = stepsFor(coparent)
  let step = 0
  let familyName = ''
  const anchors: Anchor[] = [{ dow: 2, text: '' }, { dow: 6, text: '' }]
  const people: NewParticipant[] = []
  let created = false
  let crewName: string | null = null

  const body = h('div', { class: 'onb__body' })
  const foot = h('div', { class: 'onb__foot' })
  const dots = h('div', { class: 'onb__dots', role: 'img' })
  const wrap = h('div', { class: 'onb' },
    h('div', { class: 'onb__top' }, dots, langSwitch('light')),
    body, foot)
  root.replaceChildren(wrap)

  function paintDots(): void {
    dots.setAttribute('aria-label', t('onboarding.step_of', { n: step + 1, total: steps.length }))
    dots.replaceChildren(...steps.map((_, i) => h('span', { class: ['onb__dot', i < step ? 'is-done' : '', i === step ? 'is-current' : ''] })))
  }

  const back = () => { step -= 1; draw() }

  function draw(): void {
    paintDots()
    body.replaceChildren()
    foot.replaceChildren()
    const name = steps[step]
    const inner = h('div', { class: 'onb__foot-inner' })
    foot.append(inner)
    window.scrollTo(0, 0)
    if (name === 'intro') drawIntro(inner)
    else if (name === 'privacy') drawPrivacy(inner)
    else if (name === 'pledge') drawPledge(inner)
    else drawPeople(inner)
    if (step > 0) inner.append(button({ label: t('common.action.back'), variant: 'ghost', icon: 'chevronLeft', onClick: back }))
    body.querySelector<HTMLElement>('h1')?.setAttribute('tabindex', '-1')
    body.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true })
  }

  // Decline the co-parent invitation: start an own family instead (the token is forgotten).
  const ownFamily = () => {
    coparent = false
    invite = null
    token = undefined
    sessionStorage.removeItem('vp_invite')
    steps = stepsFor(false)
    draw()
  }

  // 1 — what is this
  function drawIntro(inner: HTMLElement): void {
    if (coparent && invite) {
      const family = invite.family_name ?? ''
      body.append(
        h('div', { class: 'onb__art' }, raw(ART_CALM)),
        h('h1', null, t('onboarding.intro.title_join', { family })),
        h('p', { class: 'lead' }, invite.inviter
          ? t('onboarding.intro.lead_join', { inviter: invite.inviter, family })
          : t('onboarding.intro.lead_join_anon', { family })),
        h('p', null, t('onboarding.intro.join_check')))
      inner.prepend(
        button({ label: t('onboarding.intro.join', { family }), size: 'lg', block: true, icon: 'check', onClick: () => { step += 1; draw() } }),
        button({ label: t('onboarding.intro.own_family'), variant: 'ghost', block: true, onClick: ownFamily }))
      return
    }
    if (inviteError) body.append(h('div', { role: 'alert' }, notice(tOr(inviteError, t('common.error.generic')), { icon: 'info' })))
    body.append(
      h('div', { class: 'onb__art' }, raw(ART_CALM)),
      h('h1', null, t('onboarding.intro.title')),
      h('p', { class: 'lead' }, t('onboarding.intro.lead')),
      h('ol', { class: 'steps' }, [1, 2, 3].map(n => h('li', null,
        h('span', { class: 'steps__n', 'aria-hidden': 'true' }, n),
        h('div', null, h('strong', null, t(`onboarding.intro.s${n}.title`)), h('span', { class: 'muted' }, t(`onboarding.intro.s${n}.text`)))))))
    inner.prepend(button({ label: t('onboarding.start'), size: 'lg', block: true, iconAfter: 'arrowRight', onClick: () => { step += 1; draw() } }))
  }

  // 2 — privacy
  function drawPrivacy(inner: HTMLElement): void {
    body.append(
      h('h1', null, t('onboarding.privacy.title')),
      h('p', { class: 'lead' }, t('onboarding.privacy.lead')),
      h('ul', { class: 'bullets' }, [1, 2, 3, 4, 5].map(n => h('li', null, icon('check'), h('span', null, t(`onboarding.privacy.p${n}`))))),
      h('details', { class: 'fold' },
        h('summary', null, h('span', null, t('onboarding.privacy.kids_toggle')), icon('chevronDown')),
        h('div', { class: 'fold__body' }, [1, 2, 3, 4].map(n => h('p', null, t(`onboarding.privacy.k${n}`))))),
      h('a', { class: 'small', href: '/hjaelp' }, t('onboarding.privacy.more')))
    inner.prepend(button({ label: t('onboarding.privacy.accept'), size: 'lg', block: true, icon: 'check', onClick: () => {
      if (coparent) void finish(inner); else { step += 1; draw() }
    } }))
  }

  // 3 — the pledge and the two anchor days
  function drawPledge(inner: HTMLElement): void {
    const err = h('div', { hidden: true, role: 'alert' })
    const nameInput = h('input', { class: 'input', id: 'fam-name', type: 'text', maxlength: '60', value: familyName, placeholder: t('onboarding.pledge.name_placeholder'), autocomplete: 'off' }) as HTMLInputElement
    const cards = anchors.map((a, i) => {
      const sel = h('select', { class: 'select', id: `anchor-dow-${i}`, 'aria-label': t('onboarding.pledge.day_n', { n: i + 1 }) },
        [1, 2, 3, 4, 5, 6, 7].map(d => h('option', { value: String(d), selected: d === a.dow }, weekdayName(d)))) as HTMLSelectElement
      sel.addEventListener('change', () => { a.dow = Number(sel.value) })
      const text = h('input', { class: 'input', id: `anchor-text-${i}`, type: 'text', maxlength: '120', value: a.text, placeholder: t('onboarding.pledge.if_placeholder'), autocomplete: 'off', 'aria-describedby': 'anchor-help' }) as HTMLInputElement
      text.addEventListener('input', () => { a.text = text.value })
      const templates = h('div', { class: 'chips', role: 'group', 'aria-label': t('onboarding.pledge.templates') },
        [1, 2, 3, 4].map(n => h('button', { class: 'chip-btn', type: 'button', onClick: () => { text.value = t(`onboarding.pledge.template${n}`); a.text = text.value; text.focus() } }, t(`onboarding.pledge.template${n}`))))
      return h('section', { class: 'card anchor' },
        h('h3', null, t('onboarding.pledge.day_n', { n: i + 1 })), sel,
        h('label', { class: 'field__label', for: `anchor-text-${i}` }, t('onboarding.pledge.if_label')), text, templates)
    })
    body.append(
      h('h1', null, t('onboarding.pledge.title')),
      h('div', { class: 'pledge' }, t('onboarding.pledge.text')),
      h('p', { class: 'lead' }, t('onboarding.pledge.lead')),
      h('div', { class: 'field' }, h('label', { class: 'field__label', for: 'fam-name' }, t('onboarding.pledge.name_label')), nameInput, h('span', { class: 'field__hint' }, t('onboarding.pledge.name_hint'))),
      ...cards,
      h('p', { class: 'small muted', id: 'anchor-help' }, t('onboarding.pledge.help')),
      err)
    inner.prepend(button({ label: t('common.action.continue'), size: 'lg', block: true, iconAfter: 'arrowRight', onClick: () => {
      familyName = nameInput.value.trim()
      const fail = (key: string) => { err.replaceChildren(notice(t(key), { icon: 'info' })); err.hidden = false }
      if (!familyName) { nameInput.focus(); return fail('onboarding.pledge.err_name') }
      if (anchors[0].dow === anchors[1].dow) return fail('onboarding.pledge.err_days')
      step += 1; draw()
    } }))
  }

  // 4 — children and participants
  function drawPeople(inner: HTMLElement): void {
    const list = h('ul', { class: 'stack stack--sm' })
    const paintList = () => {
      list.replaceChildren(...people.map((p, i) => h('li', { class: 'card card--flat person' },
        h('div', { class: 'person__head' }, avatar(p.avatar_key, { size: 'md' }),
          h('div', null, h('div', { class: 'person__name' }, p.nickname), h('div', { class: 'person__meta' }, t(`onboarding.people.kind_${p.kind}`))),
          h('button', { class: 'btn btn--ghost btn--sm', type: 'button', onClick: () => { people.splice(i, 1); paintList() } }, h('span', null, t('common.action.delete')))))))
      const label = foot.querySelector('[data-testid="finish"] span')
      if (label) label.textContent = people.length ? t('onboarding.finish') : t('onboarding.finish_without')
    }
    const err = h('div', { hidden: true, role: 'alert' })
    body.append(
      h('h1', null, t('onboarding.people.title')),
      h('p', { class: 'lead' }, t('onboarding.people.lead')),
      list,
      h('div', { class: 'stack stack--sm' },
        button({ label: t('onboarding.people.add_sailor'), variant: 'secondary', block: true, icon: 'sailboat', onClick: () => openParticipantForm({ kind: 'sailor', onSubmit: async p => { people.push(p); paintList() } }) }),
        button({ label: t('onboarding.people.add_other'), variant: 'secondary', block: true, icon: 'user', onClick: () => openParticipantForm({ kind: 'other', onSubmit: async p => { people.push(p); paintList() } }) })),
      h('p', { class: 'small muted' }, t('onboarding.people.later')),
      err)
    const finishBtn = button({ label: t('onboarding.finish_without'), size: 'lg', block: true, icon: 'check', onClick: () => void finish(inner, err, finishBtn) })
    finishBtn.dataset.testid = 'finish'
    inner.prepend(finishBtn)
    paintList()
  }

  async function finish(inner: HTMLElement, err?: HTMLElement, btn?: HTMLElement): Promise<void> {
    const run = async () => {
      if (!created) {
        const [a1, a2] = anchors
        await post('/api/onboarding', {
          privacy_version: info.privacy_version, invite_token: token,
          ...(coparent ? {} : { display_name: familyName, anchor1_dow: a1.dow, anchor1_text: a1.text.trim() || null, anchor2_dow: a2.dow, anchor2_text: a2.text.trim() || null, pledge: true }),
        })
        created = true
        sessionStorage.removeItem('vp_invite')
      }
      while (people.length) {
        const p = people[0]
        await post('/api/family/participants', p)
        people.shift()
      }
      const me = await loadMe()
      if (me.tour?.features?.crews) {
        try {
          const fam = await get<{ family: { crew: { name_da: string; name_en: string } | null } }>('/api/family')
          if (fam.family.crew) crewName = getLocale() === 'en' ? fam.family.crew.name_en : fam.family.crew.name_da
        } catch { /* the crew message is a nicety */ }
      }
    }
    try {
      if (btn) await withLoading(btn, run); else await run()
    } catch (e) {
      const key = e instanceof ApiError ? e.messageKey : 'common.error.generic'
      const box = err ?? h('div', { role: 'alert' })
      box.replaceChildren(notice(tOr(key, t('common.error.generic')), { icon: 'info' }))
      box.hidden = false
      if (!err) inner.before(box)
      return
    }
    done()
  }

  function done(): void {
    body.replaceChildren(
      h('div', { class: 'onb__art' }, raw(ART_BUOY)),
      h('div', { class: 'stack crew-msg' },
        h('h1', { tabindex: '-1' }, t('onboarding.done.title')),
        crewName ? h('p', { class: 'lead' }, t('onboarding.done.crew', { crew: crewName })) : h('p', { class: 'lead' }, t('onboarding.done.text'))))
    foot.replaceChildren(h('div', { class: 'onb__foot-inner' }, button({ label: t('onboarding.done.go'), size: 'lg', block: true, variant: 'sun', iconAfter: 'arrowRight', onClick: () => navigate('/', { replace: true }) })))
    dots.replaceChildren()
  }

  draw()
}
