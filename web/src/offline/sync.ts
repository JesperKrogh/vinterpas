// Offline-first saving of sessions (spec 8, contract §6).
//
// saveSession() writes to the IndexedDB outbox first, then tries the network.
// The server upserts on the client's uuid, so a session can be sent any number
// of times (page, Background Sync, a second tab) and still exists once.
// flushQueue() runs when the app opens, on `online`, when the app returns to
// the foreground and from the service worker's Background Sync.

import { ApiError, post } from '../api'
import { today } from '../clock'
import { t } from '../i18n'
import { toast } from '../ui/toast'
import { drain, enqueue, list, patch, remove, type OutboxItem, type SendResult, type SessionPayload } from './queue'

export type { SessionPayload } from './queue'

export interface Celebration {
  /** Sailors for whom this session made the week reach 2 of 2. */
  goal_reached: string[]
  new_badges: { key: string; participant_id?: string | null }[]
}

export interface SessionResult {
  session: { id: string; performed_on: string; kind: string }
  celebration: Celebration
  duplicate?: boolean
}

export type SaveOutcome = { status: 'sent'; result: SessionResult } | { status: 'queued' }

export const QUEUE_EVENT = 'vp:queue'
export const SYNCED_EVENT = 'vp:synced'
const SYNC_TAG = 'vp-outbox'

/** A fresh uuid for a session. crypto.randomUUID needs a secure context; localhost and https both are. */
export function newId(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const hex = Array.from(b, x => x.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

/** A 4xx other than "slow down / try later" means the server will never take this session as it is. */
function isPermanent(err: unknown): boolean {
  return err instanceof ApiError && err.status >= 400 && err.status < 500 && ![401, 408, 425, 429].includes(err.status)
}

function announce(): void {
  window.dispatchEvent(new CustomEvent(QUEUE_EVENT))
}

async function registerBackgroundSync(): Promise<void> {
  try {
    const reg = await navigator.serviceWorker?.ready
    await (reg as ServiceWorkerRegistration & { sync?: { register(tag: string): Promise<void> } })?.sync?.register(SYNC_TAG)
  } catch { /* Background Sync is Chromium only; the next app open syncs instead */ }
}

/**
 * Save a session so it can never be lost. Returns `sent` with the server's answer
 * (celebration data) or `queued` when there is no connection or the server is down.
 * Throws an ApiError when the server refuses the session itself (e.g. a date too far back);
 * then nothing stays queued.
 */
export async function saveSession(input: SessionPayload): Promise<SaveOutcome> {
  const payload: SessionPayload = { ...input, logged_on: input.logged_on ?? today() }
  await enqueue(payload)
  announce()
  if (navigator.onLine !== false) {
    try {
      const result = await post<SessionResult>('/api/sessions', payload)
      await remove(payload.id)
      announce()
      return { status: 'sent', result }
    } catch (err) {
      if (isPermanent(err)) {
        await remove(payload.id)
        announce()
        throw err
      }
      // network error, 5xx, 401 or 429: keep it and try again later
    }
  }
  void registerBackgroundSync()
  return { status: 'queued' }
}

async function sendItem(item: OutboxItem): Promise<SendResult> {
  try {
    await post('/api/sessions', item.payload)
    return 'sent'
  } catch (err) {
    return isPermanent(err) ? 'drop' : 'retry'
  }
}

let flushing = false

/** Send everything that is waiting. Safe to call at any time; concurrent calls collapse into one. */
export async function flushQueue(): Promise<{ sent: number; dropped: number; left: number }> {
  if (flushing || navigator.onLine === false) return { sent: 0, dropped: 0, left: (await list()).length }
  flushing = true
  try {
    const run = () => drain(sendItem)
    // Across tabs only one flushes at a time (the server is idempotent anyway).
    const locks = (navigator as Navigator & { locks?: LockManager }).locks
    const res = locks
      ? await locks.request('vp-flush', { ifAvailable: true }, async lock => (lock ? run() : { sent: 0, dropped: 0, left: -1 }))
      : await run()
    if (res.sent || res.dropped) {
      announce()
      window.dispatchEvent(new CustomEvent(SYNCED_EVENT, { detail: res }))
    }
    return res
  } finally {
    flushing = false
  }
}

/** How many sessions are waiting to be sent. */
export async function pendingCount(): Promise<number> {
  return (await list()).length
}

/** Attach the same fun score to a queued session (the smiley tapped after the celebration). False if it has already gone out. */
export async function setQueuedFun(id: string, fun: 1 | 2 | 3): Promise<boolean> {
  return patch(id, { fun })
}

/** Wire up automatic syncing: app open, back online, back in the foreground, and messages from the service worker. */
export function startSync(): void {
  // A queued session the server will never take (too old, outside a tour) is dropped; tell the family (R1).
  window.addEventListener(SYNCED_EVENT, ev => {
    const dropped = (ev as CustomEvent<{ dropped?: number }>).detail?.dropped ?? 0
    if (dropped > 0) toast(t('log.dropped', { n: dropped }), { duration: 9000 })
  })
  void flushQueue()
  window.addEventListener('online', () => void flushQueue())
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void flushQueue()
  })
  navigator.serviceWorker?.addEventListener('message', ev => {
    if (ev.data?.type === 'vp-synced') {
      announce()
      window.dispatchEvent(new CustomEvent(SYNCED_EVENT, { detail: ev.data }))
    }
  })
}
