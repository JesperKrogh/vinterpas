// Offline (spec 12 and 15): a session logged without network is kept in the outbox and sent
// later, and the same client uuid sent 3 times gives exactly one row.
import { expect, test } from '@playwright/test'
import { apiAs, CSRF, dismissCelebration, loginViaUi, PILOT_NOW, uuid } from './helpers'

const TODAY = PILOT_NOW.slice(0, 10)

test('the same session uuid sent 3 times is stored once', async () => {
  const api = await apiAs('parent-bo')
  const home = await (await api.get('/api/home')).json() as { sailors: { participant_id: string }[] }
  const id = uuid()
  const payload = { id, performed_on: TODAY, kind: 'micro', participant_ids: [home.sailors[0].participant_id] }

  const statuses: number[] = []
  for (let i = 0; i < 3; i++) statuses.push((await api.post('/api/sessions', { data: payload })).status())
  expect(statuses).toEqual([201, 200, 200])

  const list = await (await api.get('/api/sessions')).json() as { sessions: { id: string }[] }
  expect(list.sessions.filter(s => s.id === id)).toHaveLength(1)

  await api.delete(`/api/sessions/${id}`) // leave the seed week as it was
  await api.dispose()
})

test('a session logged offline is sent once when the network is back', async ({ page, context }) => {
  await loginViaUi(page, 'parent-solo')
  await expect(page.getByTestId('log-pas')).toBeVisible()
  const before = await (await page.request.get('/api/sessions')).json() as { sessions: { id: string }[] }

  await context.setOffline(true)
  await page.getByTestId('log-pas').click()
  await page.getByTestId('log-save').click()
  await dismissCelebration(page)
  await expect(page.getByText('Gemt – sendes når du er online')).toBeVisible()

  await context.setOffline(false)
  // `online` triggers the outbox; Home refreshes when it has synced.
  await expect.poll(async () => {
    const now = await (await page.request.get('/api/sessions')).json() as { sessions: { id: string }[] }
    return now.sessions.length
  }, { timeout: 15_000 }).toBe(before.sessions.length + 1)
  await expect(page.locator('[data-pending]')).toHaveCount(0)

  // Opening the app again sends nothing twice.
  await page.reload()
  await expect(page.getByTestId('log-pas')).toBeVisible()
  const after = await (await page.request.get('/api/sessions')).json() as { sessions: { id: string }[] }
  expect(after.sessions.length).toBe(before.sessions.length + 1)
  const added = after.sessions.filter(s => !before.sessions.some(b => b.id === s.id))
  expect(added).toHaveLength(1)
  await page.request.delete(`/api/sessions/${added[0].id}`, { headers: CSRF })
})
