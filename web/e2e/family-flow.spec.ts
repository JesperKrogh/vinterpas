// Spec section 15, the five flows with two browser contexts at the same time:
//   1. A parent logs in, creates a child account and shows a pairing code.
//   2. The child pairs in the other context and logs a solo session.
//   3. The child logs a joint session with the parent.
//   4. The parent sees both sessions and undoes one.
//   5. The parent revokes the child's device: the child's next request gives 401.
import { expect, test, type BrowserContext, type Page } from '@playwright/test'
import { CSRF, dismissCelebration, loginViaUi, uniqueNick } from './helpers'

test.describe.serial('parent and child on two devices', () => {
  let parentCtx: BrowserContext
  let childCtx: BrowserContext
  let parent: Page
  let child: Page
  const nick = uniqueNick('Mio')
  let code = ''

  test.beforeAll(async ({ browser }) => {
    parentCtx = await browser.newContext()
    childCtx = await browser.newContext()
    parent = await parentCtx.newPage()
    child = await childCtx.newPage()
  })

  test.afterAll(async () => {
    // Leave Anna's family as the seed made it: undo the test sessions and remove the test child.
    const headers = CSRF
    const list = await (await parent.request.get('/api/sessions')).json() as { sessions: { id: string; participants: { nickname: string }[] }[] }
    for (const s of list.sessions.filter(x => x.participants.some(p => p.nickname === nick))) {
      await parent.request.delete(`/api/sessions/${s.id}`, { headers })
    }
    const fam = await (await parent.request.get('/api/family')).json() as { participants: { id: string; nickname: string }[] }
    const kid = fam.participants.find(p => p.nickname === nick)
    if (kid) await parent.request.delete(`/api/family/participants/${kid.id}`, { headers })
    await parentCtx.close()
    await childCtx.close()
  })

  test('1. parent logs in, adds a child and shows a pairing code', async () => {
    await loginViaUi(parent, 'parent-anna')
    await expect(parent.getByRole('heading', { name: 'Denne uge' })).toBeVisible()

    await parent.goto('/familie')
    await parent.getByRole('button', { name: 'Tilføj en sejler' }).click()
    const form = parent.getByRole('dialog')
    await form.locator('#pf-nick').fill(nick)
    await form.locator('#pf-month').selectOption('5')
    await form.locator('#pf-year').selectOption('2015')
    await form.locator('#pf-consent').check()
    await form.getByRole('button', { name: 'Tilføj', exact: true }).click()
    await expect(form).toBeHidden()

    const card = parent.getByRole('article', { name: nick })
    await expect(card).toBeVisible()
    await card.getByRole('button', { name: `Giv ${nick} appen på egen enhed` }).click()
    const sheet = parent.getByRole('dialog')
    await expect(sheet.locator('.pair-card__qr svg')).toBeVisible()
    code = (await sheet.locator('.pair-card__code').innerText()).replace(/\D/g, '')
    expect(code).toMatch(/^\d{6}$/)
  })

  test('2. the child pairs with the code and logs a solo session in two taps', async () => {
    await child.goto('/barn')
    await child.locator('#pair-code').fill(code)
    await child.getByRole('button', { name: 'Log ind', exact: true }).click()
    await expect(child.getByRole('heading', { name: `Hej ${nick}!` })).toBeVisible()
    await child.getByRole('button', { name: 'Kom i gang' }).click()

    // Tap 1: Log pas. Tap 2: Gem. Defaults are "today" and the child itself.
    await child.getByTestId('log-pas').click()
    await child.getByTestId('log-save').click()
    await dismissCelebration(child)

    const rows = child.getByTestId('week-sessions').locator('.week-session')
    await expect(rows).toHaveCount(1)
    await expect(child.locator('.home__buoys')).toContainText('1')
  })

  test('3. the child logs a joint session with the parent', async () => {
    await child.getByTestId('log-pas').click()
    const sheet = child.getByRole('dialog')
    const anna = sheet.getByRole('button', { name: 'Anna', exact: true })
    await expect(anna).toHaveAttribute('aria-pressed', 'false')
    await anna.click()
    await expect(anna).toHaveAttribute('aria-pressed', 'true')
    await child.getByTestId('log-save').click()
    await dismissCelebration(child)

    const rows = child.getByTestId('week-sessions').locator('.week-session')
    await expect(rows).toHaveCount(2)
    await expect(rows.filter({ hasText: 'Fællespas' })).toHaveCount(1)
  })

  test('4. the parent sees both sessions and undoes one', async () => {
    await parent.goto('/')
    const mine = parent.getByTestId('week-sessions').locator('.week-session').filter({ hasText: nick })
    await expect(mine).toHaveCount(2)
    await expect(mine.filter({ hasText: `logget af ${nick}` })).toHaveCount(2)

    const solo = mine.filter({ hasNotText: 'Fællespas' })
    await solo.getByRole('button', { name: 'Fortryd' }).click()
    await parent.getByRole('dialog').getByRole('button', { name: 'Ja, fortryd passet' }).click()
    await expect(parent.getByText('Passet er fortrudt.')).toBeVisible()
    await expect(mine).toHaveCount(1)
    await expect(mine).toContainText('Fællespas')

    // The server agrees: one session left for the child this week.
    const res = await parent.request.get('/api/sessions')
    const body = await res.json() as { sessions: { participants: { nickname: string }[] }[] }
    expect(body.sessions.filter(s => s.participants.some(p => p.nickname === nick))).toHaveLength(1)
  })

  test('5. the parent revokes the device and the child is logged out at once', async () => {
    expect((await child.request.get('/api/home')).status()).toBe(200)

    await parent.goto('/familie')
    const card = parent.getByRole('article', { name: nick })
    await card.locator('.device').getByRole('button', { name: 'Fjern' }).click()
    await parent.getByRole('dialog').getByRole('button', { name: 'Ja, fjern enheden' }).click()
    await expect(card.locator('.device')).toHaveCount(0)

    const res = await child.request.get('/api/home')
    expect(res.status()).toBe(401)
    expect((await res.json()).error).toBe('device_revoked')

    // In the app the child lands on the start page again.
    await child.reload()
    await expect(child.getByRole('link', { name: /Er du barn/ })).toBeVisible()
  })
})
