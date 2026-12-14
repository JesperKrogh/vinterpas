// The offline outbox: IndexedDB storage for sessions that have not reached the
// server yet (spec 8: "Log pas skriver først til IndexedDB med et UUID").
//
// This file is shared by the page and the service worker (Background Sync), so
// it uses nothing but `indexedDB` — no DOM, no app modules. When IndexedDB is
// unavailable (some private modes) it falls back to a per-page array, so
// logging still works online; it just can't survive a reload.

export interface SessionPayload {
  /** Client-generated uuid: the server upserts on it, so resending is always safe. */
  id: string
  performed_on: string
  kind: 'A' | 'B' | 'long' | 'micro' | 'bonus'
  long_base?: 'A' | 'B'
  participant_ids: string[]
  fun?: 1 | 2 | 3
  /** The app's "today" when Gem was tapped. A session synced days later is judged against this day (ADR-016). */
  logged_on?: string
}

export interface OutboxItem {
  id: string
  payload: SessionPayload
  /** Wall-clock ms when it was queued (ordering only; not used for scoring). */
  queued_at: number
  attempts: number
}

const DB_NAME = 'vinterpas'
const STORE = 'outbox'
let dbPromise: Promise<IDBDatabase | null> | null = null
const memory = new Map<string, OutboxItem>()

function open(): Promise<IDBDatabase | null> {
  if (dbPromise) return dbPromise
  dbPromise = new Promise(resolve => {
    try {
      const req = indexedDB.open(DB_NAME, 1)
      req.onupgradeneeded = () => { req.result.createObjectStore(STORE, { keyPath: 'id' }) }
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => resolve(null)
      req.onblocked = () => resolve(null)
    } catch {
      resolve(null)
    }
  })
  return dbPromise
}

function run<T>(db: IDBDatabase, mode: IDBTransactionMode, work: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode)
    const req = work(tx.objectStore(STORE))
    tx.oncomplete = () => resolve(req.result)
    tx.onerror = () => reject(tx.error)
    tx.onabort = () => reject(tx.error)
  })
}

/** Add (or replace) a queued session. */
export async function enqueue(payload: SessionPayload): Promise<OutboxItem> {
  const item: OutboxItem = { id: payload.id, payload, queued_at: Date.now(), attempts: 0 }
  const db = await open()
  if (db) await run(db, 'readwrite', s => s.put(item))
  else memory.set(item.id, item)
  return item
}

/** All queued sessions, oldest first. */
export async function list(): Promise<OutboxItem[]> {
  const db = await open()
  const items = db ? await run<OutboxItem[]>(db, 'readonly', s => s.getAll()) : [...memory.values()]
  return items.sort((a, b) => a.queued_at - b.queued_at)
}

export async function remove(id: string): Promise<void> {
  const db = await open()
  if (db) await run(db, 'readwrite', s => s.delete(id))
  else memory.delete(id)
}

export async function count(): Promise<number> {
  const db = await open()
  return db ? run<number>(db, 'readonly', s => s.count()) : memory.size
}

/** Change a queued session (e.g. add the smiley tapped after the celebration). Returns false when it was already sent. */
export async function patch(id: string, change: Partial<SessionPayload>): Promise<boolean> {
  const db = await open()
  const current = db ? await run<OutboxItem | undefined>(db, 'readonly', s => s.get(id)) : memory.get(id)
  if (!current) return false
  const next: OutboxItem = { ...current, payload: { ...current.payload, ...change } }
  if (db) await run(db, 'readwrite', s => s.put(next))
  else memory.set(id, next)
  return true
}

export async function bumpAttempts(id: string): Promise<void> {
  const db = await open()
  const current = db ? await run<OutboxItem | undefined>(db, 'readonly', s => s.get(id)) : memory.get(id)
  if (!current) return
  const next = { ...current, attempts: current.attempts + 1 }
  if (db) await run(db, 'readwrite', s => s.put(next))
  else memory.set(id, next)
}

/** What a sender says about one item: sent (remove it), drop (the server will never accept it: remove it), retry (keep it, stop for now). */
export type SendResult = 'sent' | 'drop' | 'retry'

/**
 * Send the queue oldest first through `send`. Stops at the first `retry` (we are probably
 * offline), so order is kept. Used by the page (sync.ts) and the service worker.
 */
export async function drain(send: (item: OutboxItem) => Promise<SendResult>): Promise<{ sent: number; dropped: number; left: number }> {
  let sent = 0
  let dropped = 0
  const items = await list()
  let left = items.length
  for (const item of items) {
    const result = await send(item)
    if (result === 'retry') { await bumpAttempts(item.id); break }
    await remove(item.id)
    left -= 1
    if (result === 'sent') sent += 1
    else dropped += 1
  }
  return { sent, dropped, left }
}
