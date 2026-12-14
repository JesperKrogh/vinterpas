// "Træn nu" (plan section 2): the step builder adds up to the promised minutes, and a guided
// mikropas runs to the end with Playwright's fake clock, is saved and leads back to Home.
import { expect, request, test } from '@playwright/test'
import { BASE_URL, CSRF, PILOT_NOW, apiAs, dismissCelebration, loginViaUi, setClock } from './helpers'
import { buildSteps, totalSeconds } from '../src/screens/trainSteps'
import type { PasContent } from '../src/screens/pasContent'

test('buildSteps: A/B 5½ and 9 min, langt pas 13½, mikropas 3 (times from content/pas.json)', async () => {
  const ctx = await request.newContext({ baseURL: BASE_URL })
  const c = await (await ctx.get('/api/content')).json() as PasContent
  await ctx.dispose()
  const min = (kind: Parameters<typeof buildSteps>[0], m: number, base?: 'A' | 'B') => totalSeconds(buildSteps(kind, m, c, { base })) / 60

  for (const k of ['A', 'B'] as const) {
    expect(min(k, c.types[k].minutes.short)).toBe(c.types[k].minutes.short)
    expect(min(k, c.types[k].minutes.normal)).toBe(c.types[k].minutes.normal)
  }
  expect(min('long', c.types.long.minutes, 'A')).toBe(c.types.long.minutes)
  expect(min('long', c.types.long.minutes, 'B')).toBe(c.types.long.minutes)
  expect(min('micro', c.types.micro.minutes)).toBe(c.types.micro.minutes)
  expect(buildSteps('bonus', 0, c)).toEqual([])
  // The promised summary "min 3, normalt 9, max 13½" matches the pas themselves.
  expect([min('micro', 3), min('A', 9), min('long', 13.5)]).toEqual([c.time_summary.min, c.time_summary.normal, c.time_summary.max])
  expect([min('A', 5.5), min('B', 5.5), min('A', 9), min('long', 13.5, 'B')]).toEqual([5.5, 5.5, 9, 13.5])

  // Mikropas: 3 × (15 s switch + 45 s work), no warm-up or stretch.
  const micro = buildSteps('micro', 3, c)
  expect(micro.map(s => [s.type, s.seconds])).toEqual([['switch', 15], ['work', 45], ['switch', 15], ['work', 45], ['switch', 15], ['work', 45]])
  // A, 2 rounds: warm-up, a 15 s switch before each of the 12 stations, then straight to the stretch.
  const a = buildSteps('A', 9, c)
  expect(a[0].type).toBe('warmup')
  expect(a[a.length - 1].type).toBe('cooldown')
  expect(a.filter(s => s.type === 'work')).toHaveLength(12)
  expect(a.filter(s => s.type === 'switch')).toHaveLength(12)
  expect(a.filter(s => s.type === 'switch').every(s => s.seconds === c.format.switch_s)).toBe(true)
  for (let i = 0; i < a.length; i++) if (a[i].type === 'work') expect(a[i - 1].type).toBe('switch')
})

test('a guided mikropas runs to the end, is saved and leads back to Home', async ({ page }) => {
  await page.clock.install()
  await loginViaUi(page, 'parent-anna')
  const before = await (await page.request.get('/api/sessions')).json() as { sessions: { id: string }[] }

  await page.goto('/traen/micro')
  await page.getByTestId('train-start').click()
  await expect(page.getByTestId('train-pause')).toBeVisible()
  // No tab bar in focus mode.
  await expect(page.locator('.tabbar')).toHaveCount(0)

  await page.clock.fastForward('03:10')
  await expect(page.getByTestId('train-done')).toBeVisible()
  await expect(page.getByRole('heading', { name: /Færdig!/ })).toBeVisible()

  await page.getByTestId('train-save').click()
  await dismissCelebration(page)
  await expect(page).toHaveURL(url => url.pathname === '/')

  const after = await (await page.request.get('/api/sessions')).json() as { sessions: { id: string; kind: string }[] }
  const added = after.sessions.filter(s => !before.sessions.some(b => b.id === s.id))
  expect(added).toHaveLength(1)
  expect(added[0].kind).toBe('micro')
  await page.request.delete(`/api/sessions/${added[0].id}`, { headers: CSRF }) // leave the seed week as it was
})

test('stopping early still offers to log the pas', async ({ page }) => {
  await loginViaUi(page, 'parent-anna')
  await page.goto('/traen/a?min=5.5')
  await page.getByTestId('train-start').click()
  await page.getByTestId('train-stop').click()
  await expect(page.getByRole('button', { name: 'Log alligevel' })).toBeVisible()
  await page.getByRole('button', { name: 'Afslut uden at logge' }).click()
  await expect(page).toHaveURL(url => url.pathname === '/')
})

/** Undo the sessions a test added, so the seed week is as it was. */
async function undoNew(page: import('@playwright/test').Page, before: { id: string }[]): Promise<{ id: string; kind: string }[]> {
  const after = await (await page.request.get('/api/sessions')).json() as { sessions: { id: string; kind: string }[] }
  const added = after.sessions.filter(s => !before.some(b => b.id === s.id))
  for (const s of added) await page.request.delete(`/api/sessions/${s.id}`, { headers: CSRF })
  return added
}

test('Home "Træn nu" → mikropas → Gem → Home shows today\'s dot and "trænet i dag"', async ({ page }) => {
  await page.clock.install()
  await loginViaUi(page, 'parent-anna')
  const before = (await (await page.request.get('/api/sessions')).json() as { sessions: { id: string }[] }).sessions
  try {
    await expect(page.locator('.week-day.is-today')).not.toHaveClass(/is-on/)
    await page.locator('.time-chip[data-minutes="3"]').click()
    await expect(page.getByTestId('train-now')).toHaveAttribute('href', /^\/traen\/micro\?p=/)
    await page.getByTestId('train-now').click()
    await page.getByTestId('train-start').click()
    await page.clock.fastForward('03:10')
    // A parent starts with everyone preselected (a family pas counts for each); ?p= only guarantees the sailor is in.
    const all = await page.locator('.log__people [aria-pressed]').count()
    expect(all).toBeGreaterThan(1)
    await expect(page.locator('.log__people [aria-pressed="true"]')).toHaveCount(all)
    await page.getByTestId('train-save').click()
    await dismissCelebration(page)
    await expect(page).toHaveURL(url => url.pathname === '/')
    await expect(page.locator('.today.is-done')).toBeVisible()
    await expect(page.locator('.week-day.is-today')).toHaveClass(/is-on/)
  } finally {
    const added = await undoNew(page, before)
    expect(added.map(s => s.kind)).toEqual(['micro'])
  }
})

test('a child trains on its own device: Træn nu → Gem, the child is always in the pas', async ({ page }) => {
  await page.clock.install()
  // The parent lists and undoes (a child can't undo).
  const parent = await apiAs('parent-anna')
  const list = async () => (await (await parent.get('/api/sessions')).json() as { sessions: { id: string }[] }).sessions
  const before = await list()
  await loginViaUi(page, 'child-ida')
  await page.goto('/')
  try {
    await page.locator('.time-chip[data-minutes="3"]').click()
    await page.getByTestId('train-now').click()
    await page.getByTestId('train-start').click()
    await page.clock.fastForward('03:10')
    await expect(page.locator('.log__me')).toBeVisible()
    await page.getByTestId('train-save').click()
    await dismissCelebration(page)
    await expect(page.locator('.today.is-done')).toBeVisible()
  } finally {
    const added = (await list()).filter(s => !before.some(b => b.id === s.id))
    for (const s of added) await parent.delete(`/api/sessions/${s.id}`)
    await parent.dispose()
    expect(added).toHaveLength(1)
  }
})

test('a week at 2/2 suggests a calm mikropas as extra sejlads', async ({ page }) => {
  await loginViaUi(page, 'parent-anna')
  const home = await (await page.request.get('/api/home')).json() as { sailors: { participant_id: string; nickname: string }[] }
  const ida = home.sailors.find(s => s.nickname === 'Ida')!
  const id = crypto.randomUUID()
  const res = await page.request.post('/api/sessions', { headers: CSRF, data: { id, performed_on: '2026-12-17', kind: 'B', participant_ids: [ida.participant_id] } })
  expect(res.ok(), await res.text()).toBeTruthy()
  try {
    await page.goto('/')
    await expect(page.getByTestId('train-now')).toHaveAttribute('href', /^\/traen\/micro/)
    await expect(page.locator('.time-chip[data-minutes="3"]')).toHaveAttribute('aria-checked', 'true')
    await expect(page.locator('.today__title')).toContainText('Ugen er hjemme')
    await expect(page.locator('.today__sub')).toContainText('Ekstra sejlads')
  } finally {
    await page.request.delete(`/api/sessions/${id}`, { headers: CSRF })
  }
})

test('harbour stay (7.1.2027): no "Træn nu" on Home, the picker shows the harbour card', async ({ page }) => {
  await setClock('2027-01-07T12:00:00+01:00')
  try {
    await loginViaUi(page, 'parent-anna')
    await page.goto('/')
    await expect(page.locator('.home')).toBeVisible()
    await expect(page.getByTestId('train-now')).toHaveCount(0)
    await page.goto('/traen/a')
    await expect(page.getByTestId('train-start')).toHaveCount(0)
    await expect(page.getByText(/Havneophold|Sjælland Rundt/).first()).toBeVisible()
  } finally {
    await setClock(PILOT_NOW)
  }
})
