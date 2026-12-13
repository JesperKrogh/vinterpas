/// <reference lib="webworker" />
// Service worker (hand-written, ADR-011). Built separately by vite.config.ts into
// /sw.js as one classic script. Four jobs:
//  1. App shell: the files listed in /precache.json (written at build time) are
//     cached on install, so the app opens with no network.
//  2. Exercise pages and videos: /pas pages open offline; the animations are
//     cached the first time they are played.
//  3. Background Sync: sends the session outbox (offline/queue.ts) when the
//     connection returns, even if the app is closed.
//  4. Web push: shows the reminder and sets the app badge (spec 8).
// API calls are never cached, except /api/content (the exercise texts).

import { drain, type OutboxItem, type SendResult } from './offline/queue'

declare const self: ServiceWorkerGlobalScope

const SHELL = 'vp-shell-'
const META = 'vp-meta'
const RUNTIME = 'vp-runtime-v1'
const SYNC_TAG = 'vp-outbox'

interface Precache { version: string; files: string[] }

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const res = await fetch('/precache.json', { cache: 'no-store' })
    const manifest = (await res.json()) as Precache
    const cache = await caches.open(SHELL + manifest.version)
    // Not addAll: one missing optional file must not stop the whole install.
    await Promise.all(manifest.files.map(async url => {
      try { await cache.add(new Request(url, { cache: 'reload' })) } catch { /* the next install retries */ }
    }))
    await (await caches.open(META)).put('/version', new Response(manifest.version))
    await self.skipWaiting()
  })())
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const meta = await (await caches.open(META)).match('/version')
    const current = meta ? SHELL + (await meta.text()) : null
    for (const name of await caches.keys()) {
      if (name.startsWith(SHELL) && name !== current) await caches.delete(name)
    }
    await self.clients.claim()
  })())
})

/** Serve a stored full response as a 206 when the browser asks for a byte range (video needs it). */
async function rangeResponse(req: Request, full: Response): Promise<Response> {
  const header = req.headers.get('range')
  const m = header && /bytes=(\d*)-(\d*)/.exec(header)
  if (!m) return full
  const buf = await full.clone().arrayBuffer()
  const start = m[1] ? Number(m[1]) : 0
  const end = m[2] ? Math.min(Number(m[2]), buf.byteLength - 1) : buf.byteLength - 1
  return new Response(buf.slice(start, end + 1), {
    status: 206,
    headers: {
      'Content-Type': full.headers.get('Content-Type') || 'video/mp4',
      'Content-Range': `bytes ${start}-${end}/${buf.byteLength}`,
      'Content-Length': String(end - start + 1),
      'Accept-Ranges': 'bytes',
    },
  })
}

async function cacheFirst(req: Request): Promise<Response> {
  const hit = await caches.match(req)
  if (hit) return hit
  const res = await fetch(req)
  if (res.ok) (await caches.open(RUNTIME)).put(req, res.clone()).catch(() => {})
  return res
}

async function staleWhileRevalidate(req: Request): Promise<Response> {
  const cache = await caches.open(RUNTIME)
  const hit = await cache.match(req)
  const network = fetch(req).then(res => { if (res.ok) cache.put(req, res.clone()).catch(() => {}); return res })
  if (hit) { network.catch(() => {}); return hit }
  return network
}

/** Videos: cached whole the first time (the browser asks for ranges, which can't be cached), then served with range support. */
async function video(req: Request): Promise<Response> {
  const cache = await caches.open(RUNTIME)
  const key = new Request(req.url)
  const hit = await cache.match(key)
  if (hit) return rangeResponse(req, hit)
  // Warm the cache in the background, play from the network meanwhile.
  fetch(key).then(res => { if (res.status === 200) cache.put(key, res).catch(() => {}) }).catch(() => {})
  return fetch(req)
}

async function navigation(req: Request): Promise<Response> {
  try {
    const net = await Promise.race([
      fetch(req),
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error('slow')), 4000)),
    ])
    return net
  } catch {
    // Offline or slow: every screen is the same single-page shell.
    return (await caches.match('/')) ?? (await caches.match('/index.html')) ?? Response.error()
  }
}

self.addEventListener('fetch', event => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return
  const p = url.pathname
  if (p.startsWith('/auth/') || (p.startsWith('/dev/') && p !== '/dev/login' && p !== '/dev/ui')) return
  if (p === '/api/content') { event.respondWith(staleWhileRevalidate(req)); return }
  if (p.startsWith('/api/')) return
  if (p.startsWith('/animations/')) { event.respondWith(video(req)); return }
  if (req.mode === 'navigate') { event.respondWith(navigation(req)); return }
  if (p.startsWith('/assets/') || p.startsWith('/fonts/') || p.startsWith('/icons/') || p === '/manifest.webmanifest') {
    event.respondWith(cacheFirst(req)); return
  }
  if (p.endsWith('.pdf')) { event.respondWith(staleWhileRevalidate(req)) }
})

// ── Background Sync: send the session outbox ──────────────────────────────

async function sendItem(item: OutboxItem): Promise<SendResult> {
  try {
    const res = await fetch('/api/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'vinterpas', Accept: 'application/json' },
      body: JSON.stringify(item.payload),
      credentials: 'same-origin',
    })
    if (res.ok) return 'sent'
    // Same rule as offline/sync.ts: the server will never take it as it is.
    return res.status >= 400 && res.status < 500 && ![401, 408, 425, 429].includes(res.status) ? 'drop' : 'retry'
  } catch {
    return 'retry'
  }
}

async function flush(): Promise<void> {
  const res = await drain(sendItem)
  if (res.sent || res.dropped) {
    for (const client of await self.clients.matchAll({ type: 'window' })) client.postMessage({ type: 'vp-synced', ...res })
  }
  if (res.left > 0) throw new Error('outbox not empty') // makes the browser retry the sync later
}

self.addEventListener('sync', event => {
  const e = event as ExtendableEvent & { tag: string }
  if (e.tag === SYNC_TAG) e.waitUntil(flush())
})

// ── Web push ───────────────────────────────────────────────────────────────

interface PushData { title?: string; body?: string; url?: string; tag?: string; badge?: number }

self.addEventListener('push', event => {
  let data: PushData = {}
  try { data = event.data ? (event.data.json() as PushData) : {} } catch { data = { body: event.data?.text() } }
  event.waitUntil((async () => {
    await self.registration.showNotification(data.title || 'KØS Vinterpas', {
      body: data.body || '',
      tag: data.tag || 'vinterpas',
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      data: { url: data.url || '/' },
    })
    const nav = self.navigator as WorkerNavigator & { setAppBadge?: (n?: number) => Promise<void> }
    if (data.badge && nav.setAppBadge) await nav.setAppBadge(data.badge).catch(() => {})
  })())
})

self.addEventListener('notificationclick', event => {
  event.notification.close()
  const url = new URL((event.notification.data as { url?: string } | undefined)?.url || '/', self.location.origin).href
  event.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const open = all.find(c => 'focus' in c)
    if (open) { await open.focus(); if ('navigate' in open) await (open as WindowClient).navigate(url).catch(() => {}) }
    else await self.clients.openWindow(url)
  })())
})
