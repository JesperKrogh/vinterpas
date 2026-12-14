// Screenshots for the guides (spec 16.2): `make docs-screenshots` regenerates docs/img/*.png from
// the seed data at 390×844 (2× pixels), Danish. Skipped in the normal suite (needs SCREENSHOTS=1).
// Only seed personas appear on the pictures: no real children's data.
//
// SHOTS_EN_DIR (optional) also saves English variants of the Home and training screens there.
import { expect, test, type Page } from '@playwright/test'
import { CSRF, loginViaUi } from './helpers'

const OUT = process.env.SHOTS_DIR || '/docs-img'
const EN_OUT = process.env.SHOTS_EN_DIR || ''

test.skip(!process.env.SCREENSHOTS, 'set SCREENSHOTS=1 (make docs-screenshots)')
test.use({ deviceScaleFactor: 2, viewport: { width: 390, height: 844 } })
test.describe.configure({ mode: 'serial' })

/** Let fonts, images and the first data arrive, and stop the caret and animations from blinking into the picture. */
async function settle(page: Page): Promise<void> {
  await page.waitForLoadState('networkidle')
  await page.evaluate(() => document.fonts.ready)
  await page.addStyleTag({ content: '*, *::before, *::after { caret-color: transparent !important; transition: none !important; animation-duration: 0s !important; }' })
  await page.waitForTimeout(300)
}

async function shot(page: Page, name: string, dir = OUT): Promise<void> {
  await settle(page)
  await page.screenshot({ path: `${dir}/${name}.png` })
}

/** Home (with the Today card) and the training screens; run once per language. */
async function homeAndTrain(page: Page, dir: string, all: boolean): Promise<void> {
  await page.goto('/')
  await expect(page.getByTestId('train-now')).toBeVisible()
  await shot(page, 'parent-home', dir)

  if (all) {
    await page.getByTestId('log-pas').click()
    await expect(page.getByTestId('log-save')).toBeVisible()
    await shot(page, 'parent-log', dir)
    await page.keyboard.press('Escape')

    await page.goto('/traen')
    await expect(page.locator('.train-pick').first()).toBeVisible()
    await shot(page, 'train-picker', dir)
  }

  // A running station: past the 60 s warm-up and the 15 s switch, a few seconds into the first work step.
  await page.goto('/traen/a?min=9')
  await page.getByTestId('train-start').click()
  await page.clock.runFor(79_000)
  await expect(page.locator('.train-run[data-step="work"]')).toBeVisible()
  await shot(page, 'train-running', dir)

  if (all) {
    await page.goto('/traen/micro')
    await page.getByTestId('train-start').click()
    await page.clock.runFor(185_000)
    await expect(page.getByTestId('train-save')).toBeVisible()
    await shot(page, 'train-done', dir)
  }
}

test('parent: landing, install, home, log sheet, training, family, settings', async ({ page }) => {
  await page.clock.install() // time flows normally; the training shots jump it forward
  await page.goto('/')
  await shot(page, 'landing')
  await page.goto('/installer')
  await shot(page, 'install')

  await loginViaUi(page, 'parent-anna')
  await homeAndTrain(page, OUT, true)

  await page.goto('/familie')
  await shot(page, 'parent-family')
  await page.goto('/indstillinger')
  await shot(page, 'parent-settings')

  if (EN_OUT) {
    const set = (locale: string) => page.request.patch('/api/family', { data: { locale }, headers: CSRF })
    expect((await set('en')).ok()).toBeTruthy()
    try {
      await page.evaluate(() => localStorage.setItem('vp_locale', 'en'))
      await homeAndTrain(page, EN_OUT, false)
    } finally {
      await set('da')
      await page.evaluate(() => localStorage.setItem('vp_locale', 'da'))
    }
  }
})

test('child: pairing page, home, help', async ({ page }) => {
  await page.goto('/barn')
  await shot(page, 'child-pair')
  await loginViaUi(page, 'child-ida')
  await page.goto('/')
  await expect(page.getByTestId('train-now')).toBeVisible()
  await shot(page, 'child-home')
  await page.goto('/hjaelp')
  await shot(page, 'child-help')
})

test('admin: menu, tour, invitations, pilot status', async ({ page }) => {
  await loginViaUi(page, 'admin-alice')
  for (const [path, name] of [['/admin', 'admin-menu'], ['/admin/tur', 'admin-tour'], ['/admin/invitationer', 'admin-invites'], ['/admin/pilot', 'admin-pilot']]) {
    await page.goto(path)
    await shot(page, name)
  }
})
