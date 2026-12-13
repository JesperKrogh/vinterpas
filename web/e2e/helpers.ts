// Shared helpers for the e2e tests: dev login, the admin clock and CSRF-correct API calls.
import { expect, request, type APIRequestContext, type Page } from '@playwright/test'

export const BASE_URL = process.env.BASE_URL || 'http://localhost:8080'
/** Friday in the first pilot week (Ven Rundt, "Uge 51"): the seed data is made for this moment. */
export const PILOT_NOW = '2026-12-18T17:00:00+01:00'

/** Headers every state-changing request needs (contract 4: CSRF). */
export const CSRF = { 'X-Requested-With': 'vinterpas', Origin: BASE_URL }

/** An API context logged in as a seed persona via POST /dev/login-as. */
export async function apiAs(persona: string): Promise<APIRequestContext> {
  const ctx = await request.newContext({ baseURL: BASE_URL, extraHTTPHeaders: CSRF })
  const res = await ctx.post('/dev/login-as', { data: { persona } })
  expect(res.ok(), `dev login as ${persona}: ${res.status()}`).toBeTruthy()
  return ctx
}

/** Set (or with null clear) the app's fake time as the seeded admin. */
export async function setClock(at: string | null): Promise<void> {
  const admin = await apiAs('admin-alice')
  const res = await admin.put('/api/admin/clock', { data: { at, running: false } })
  expect(res.ok(), `PUT /api/admin/clock: ${res.status()} ${await res.text()}`).toBeTruthy()
  await admin.dispose()
}

/** Log in through the real /dev/login screen by tapping the persona, and wait for Home. */
export async function loginViaUi(page: Page, persona: string): Promise<void> {
  await page.goto('/dev/login')
  await page.locator(`button[data-persona="${persona}"]`).click()
  await page.waitForURL(url => !url.pathname.startsWith('/dev/'))
}

/** A fresh, unique nickname (2-20 chars), so the suite can run again on the same data. */
export function uniqueNick(prefix: string): string {
  return `${prefix}${Math.floor(1000 + Math.random() * 9000)}`
}

/** Close the celebration and the one-tap smiley question that follows a saved session. */
export async function dismissCelebration(page: Page): Promise<void> {
  const skip = page.getByRole('button', { name: /Spring over|Skip/ })
  await skip.click({ timeout: 15_000 })
  await expect(skip).toBeHidden()
}

/** A random v4 uuid (the client id of a session). */
export function uuid(): string {
  return crypto.randomUUID()
}
