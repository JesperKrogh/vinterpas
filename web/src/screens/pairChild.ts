// /barn — a child pairs its own device (spec 2.3, 4.14). Two tabs: "Scan kode" (camera + QR where the
// browser can read QR codes, always the 6-digit field) and "Delt enhed" (picture code; shown disabled
// unless the tour has the picture_code feature). No e-mail, no password: the code comes from a parent.

import './family.css'
import { ApiError, post } from '../api'
import { append, h, icon, raw } from '../dom'
import { t, tOr } from '../i18n'
import { navigate, type Params } from '../router'
import { getMe, loadMe } from '../state'
import { avatar } from '../ui/avatar'
import { ART_BUOY } from '../ui/art'
import { button, withLoading } from '../ui/button'
import { notice } from '../ui/card'
import { langSwitch } from '../ui/langswitch'
import { isIos, isStandalone } from '../offline/pwa'

interface Detector { detect(source: CanvasImageSource): Promise<{ rawValue: string }[]> }
type DetectorCtor = new (o: { formats: string[] }) => Detector

export function render(root: HTMLElement, _params: Params): (() => void) | void {
  const me = getMe()
  if (me.principal.kind === 'child') { navigate('/', { replace: true }); return }
  const pictureCode = Boolean(me.tour?.features?.picture_code)
  let tab: 'scan' | 'shared' = 'scan'
  let stream: MediaStream | null = null
  let timer = 0

  const stopCamera = () => {
    window.clearInterval(timer)
    stream?.getTracks().forEach(tr => tr.stop())
    stream = null
  }

  const panel = h('div', { class: 'pair__panel' })
  const tabs = h('div', { class: 'segmented', role: 'tablist', 'aria-label': t('child.tabs') },
    h('button', { type: 'button', role: 'tab', id: 'tab-scan', 'aria-selected': 'true', 'aria-controls': 'pair-panel', onClick: () => select('scan') }, t('child.tab_scan')),
    h('button', { type: 'button', role: 'tab', id: 'tab-shared', 'aria-selected': 'false', 'aria-controls': 'pair-panel', disabled: !pictureCode, onClick: () => select('shared') }, t('child.tab_shared')))
  panel.setAttribute('role', 'tabpanel')
  panel.id = 'pair-panel'

  root.replaceChildren(h('div', { class: 'pair' },
    h('div', { class: 'pair__body' },
      h('div', { class: 'row row--between' }, h('span', { class: 'chip chip--sun' }, icon('anchor'), t('common.app_name')), langSwitch('dark')),
      h('h1', null, t('child.title')),
      h('p', { class: 'lead' }, t('child.lead')),
      // iOS keeps a separate cookie jar for the home-screen app (spec 8): pair inside the installed app, not in Safari.
      isIos() && !isStandalone()
        ? h('div', { class: 'stack stack--sm' }, notice(t('child.ios_first'), { icon: 'smartphone' }),
            h('a', { class: 'btn btn--secondary btn--block', href: '/installer' }, icon('smartphone'), h('span', null, t('child.ios_guide'))))
        : null,
      tabs, panel,
      h('a', { class: 'btn btn--ghost btn--block', href: '/' }, icon('chevronLeft'), h('span', null, t('child.back'))))))

  function select(next: 'scan' | 'shared'): void {
    tab = next
    stopCamera()
    tabs.querySelectorAll('button').forEach(b => b.setAttribute('aria-selected', String(b.id === `tab-${tab}`)))
    panel.setAttribute('aria-labelledby', `tab-${tab}`)
    if (tab === 'scan') drawScan(); else drawShared()
  }

  function drawShared(): void {
    panel.replaceChildren(h('p', null, t('child.shared_text')))
  }

  function drawScan(): void {
    const Detector = (window as unknown as { BarcodeDetector?: DetectorCtor }).BarcodeDetector
    const canCamera = Boolean(Detector) && Boolean(navigator.mediaDevices?.getUserMedia)
    const error = h('div', { class: 'pair__error', hidden: true, role: 'alert' })
    const input = h('input', { class: 'input input--code', id: 'pair-code', type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '7', placeholder: '000000', 'aria-label': t('child.code_label') }) as HTMLInputElement
    const video = h('video', { class: 'pair__video', playsinline: true, muted: true, hidden: true, 'aria-label': t('child.camera_label') }) as HTMLVideoElement
    video.muted = true

    /** Pair with typed digits, or with the long token from a scanned QR (`{ token }`). */
    const submit = async (code: string | { token: string }, btn?: HTMLElement): Promise<void> => {
      error.hidden = true
      let payload: { code: string } | { token: string }
      if (typeof code === 'string') {
        const clean = code.replace(/\D/g, '')
        if (clean.length !== 6) { error.replaceChildren(notice(t('child.err_length'), { icon: 'info' })); error.hidden = false; return }
        payload = { code: clean }
      } else {
        payload = code
      }
      stopCamera()
      try {
        const run = () => post<{ participant: { nickname: string; avatar_key: string } }>('/api/child/pair', { ...payload, label: deviceLabel() })
        const res = btn ? await withLoading(btn, run) : await run()
        await loadMe()
        welcome(res.participant)
      } catch (err) {
        const key = err instanceof ApiError ? err.messageKey : 'common.error.generic'
        const text = err instanceof ApiError && err.code === 'invalid_code' ? t('child.err_invalid') : tOr(key, t('common.error.generic'))
        error.replaceChildren(notice(text, { icon: 'info' }))
        error.hidden = false
        input.focus()
      }
    }
    input.addEventListener('input', () => { input.value = input.value.replace(/[^\d ]/g, '') })
    const go = button({ label: t('child.go'), size: 'lg', block: true, icon: 'check', onClick: () => void submit(input.value, go) })

    const camera = canCamera ? button({ label: t('child.open_camera'), variant: 'secondary', block: true, icon: 'qr', onClick: async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false })
        video.srcObject = stream
        video.hidden = false
        await video.play()
        const det = new Detector!({ formats: ['qr_code'] })
        timer = window.setInterval(async () => {
          try {
            const hit = (await det.detect(video))[0]?.rawValue
            if (!hit) return
            const token = hit.match(/[?&]t=([A-Za-z0-9_-]{20,64})/)?.[1]
            if (token) { void submit({ token }); return }
            const code = hit.match(/[?&]code=(\d{6})/)?.[1] ?? (/^\d{6}$/.test(hit) ? hit : null)
            if (code) { input.value = code; void submit(code) }
          } catch { /* a frame that can't be read: try the next */ }
        }, 300)
      } catch {
        error.replaceChildren(notice(t('child.err_camera'), { icon: 'info' }))
        error.hidden = false
      }
    } }) : null

    panel.replaceChildren()
    append(panel, h('p', null, t('child.scan_text')), camera, video,
      h('div', { class: 'field' }, h('label', { class: 'field__label', for: 'pair-code' }, canCamera ? t('child.or_code') : t('child.code_label')), input),
      error, go)
    // A QR scanned with the phone's own camera opens /barn?t=<token> (older codes: /barn?code=123456).
    const query = new URLSearchParams(location.search)
    const qrToken = query.get('t')
    const prefill = query.get('code')
    if (qrToken && /^[A-Za-z0-9_-]{20,64}$/.test(qrToken)) { history.replaceState(null, '', location.pathname); void submit({ token: qrToken }) }
    else if (prefill && /^\d{6}$/.test(prefill)) { input.value = prefill; history.replaceState(null, '', location.pathname); void submit(prefill) }
  }

  function welcome(p: { nickname: string; avatar_key: string }): void {
    root.replaceChildren(h('div', { class: 'pair' }, h('div', { class: 'pair__body' },
      h('div', { class: 'onb__art' }, raw(ART_BUOY)),
      h('div', { class: 'row', style: 'justify-content:center' }, avatar(p.avatar_key, { size: 'xl', ring: true })),
      h('h1', { class: 'center', tabindex: '-1' }, t('child.welcome', { name: p.nickname })),
      h('p', { class: 'lead center' }, t('child.welcome_text')),
      button({ label: t('child.start'), variant: 'sun', size: 'lg', block: true, iconAfter: 'arrowRight', onClick: () => navigate('/', { replace: true }) }))))
    root.querySelector<HTMLElement>('h1')?.focus()
  }

  select('scan')
  return stopCamera
}

/** A short name for this device in the parent's list, e.g. "Android" or "iPhone". Never anything personal. */
function deviceLabel(): string {
  const ua = navigator.userAgent
  if (/iPad/.test(ua)) return 'iPad'
  if (/iPhone|iPod/.test(ua)) return 'iPhone'
  if (/Android/.test(ua)) return /Mobile/.test(ua) ? 'Android' : 'Android tablet'
  return t('child.device_label')
}
