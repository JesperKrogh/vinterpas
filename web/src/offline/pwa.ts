// Installing and notifications (spec 8). Two rules matter:
//  - iOS only allows web push for an app on the home screen, so there the install guide comes first.
//  - Notification.requestPermission() may only be called from a click, never on load.

import { del, get, post } from '../api'

export function isStandalone(): boolean {
  return window.matchMedia?.('(display-mode: standalone)').matches || (navigator as Navigator & { standalone?: boolean }).standalone === true
}

export function isIos(): boolean {
  const ua = navigator.userAgent
  // iPadOS 13+ says "Macintosh" but has touch.
  return /iPad|iPhone|iPod/.test(ua) || (ua.includes('Macintosh') && navigator.maxTouchPoints > 1)
}

// ── Android / Chromium: beforeinstallprompt ───────────────────────────────

interface InstallPromptEvent extends Event { prompt(): Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }
let deferred: InstallPromptEvent | null = null
const listeners = new Set<() => void>()

/** Call once at boot: the browser fires beforeinstallprompt early, so it must be caught before any screen asks. */
export function captureInstallPrompt(): void {
  window.addEventListener('beforeinstallprompt', ev => {
    ev.preventDefault()
    deferred = ev as InstallPromptEvent
    listeners.forEach(fn => fn())
  })
  window.addEventListener('appinstalled', () => { deferred = null; listeners.forEach(fn => fn()) })
}

export function canPromptInstall(): boolean {
  return deferred !== null
}

export function onInstallPromptChange(fn: () => void): () => void {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

/** Show the browser's install dialog. Call from a click. */
export async function promptInstall(): Promise<boolean> {
  if (!deferred) return false
  const ev = deferred
  deferred = null
  await ev.prompt()
  const { outcome } = await ev.userChoice
  listeners.forEach(fn => fn())
  return outcome === 'accepted'
}

// ── Web push ───────────────────────────────────────────────────────────────

export type PushState = 'unsupported' | 'needs_install' | 'server_off' | 'denied' | 'off' | 'on'

function urlBase64ToBytes(b64: string): Uint8Array<ArrayBuffer> {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4)
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'))
  const out = new Uint8Array(new ArrayBuffer(raw.length))
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

/** Whether this device can turn reminders on, and whether they already are. */
export async function pushState(): Promise<PushState> {
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
    return isIos() && !isStandalone() ? 'needs_install' : 'unsupported'
  }
  if (isIos() && !isStandalone()) return 'needs_install'
  if (Notification.permission === 'denied') return 'denied'
  try {
    const reg = await navigator.serviceWorker.getRegistration()
    const sub = await reg?.pushManager.getSubscription()
    if (sub) return 'on'
    const key = await get<{ enabled: boolean }>('/api/push/key')
    return key.enabled ? 'off' : 'server_off'
  } catch {
    return 'unsupported'
  }
}

/**
 * Ask for permission and subscribe. MUST be called straight from a click handler.
 * Returns the new state ('on', or 'denied' when the user said no).
 */
export async function enablePush(): Promise<PushState> {
  const permission = await Notification.requestPermission() // first await: still inside the click
  if (permission !== 'granted') return permission === 'denied' ? 'denied' : 'off'
  const reg = await navigator.serviceWorker.getRegistration()
  if (!reg) return 'unsupported' // no service worker (dev server)
  const { enabled, public_key } = await get<{ enabled: boolean; public_key: string | null }>('/api/push/key')
  if (!enabled || !public_key) return 'server_off'
  const sub = (await reg.pushManager.getSubscription()) ?? await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToBytes(public_key) })
  await post('/api/push/subscription', { subscription: sub.toJSON() })
  return 'on'
}

export async function disablePush(): Promise<void> {
  const reg = await navigator.serviceWorker.getRegistration()
  const sub = await reg?.pushManager.getSubscription()
  if (!sub) return
  await del('/api/push/subscription', { endpoint: sub.endpoint })
  await sub.unsubscribe()
}
