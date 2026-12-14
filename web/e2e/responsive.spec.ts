// Responsive check (ADR-022): screenshots of the main screens at a phone, two tablet and a desktop
// size, for a person to look at. Skipped in the normal suite (needs RESPONSIVE=1):
//
//   docker compose --profile e2e run --rm -e RESPONSIVE=1 e2e npx playwright test responsive.spec.ts
//
// The pictures land in web/e2e/responsive/<size>/<name>.png (gitignored). ONLY=parent|child|admin|anon
// limits the run to one persona; SIZES=phone,desktop to some sizes.
import { expect, test, type Page } from '@playwright/test'
import { loginViaUi } from './helpers'

const OUT = process.env.RESPONSIVE_DIR || '/web/e2e/responsive'
const ALL_SIZES = {
  phone: { width: 390, height: 844 },
  tablet: { width: 820, height: 1180 },
  'tablet-land': { width: 1180, height: 820 },
  desktop: { width: 1440, height: 900 },
} as const
type SizeKey = keyof typeof ALL_SIZES
const SIZES = (process.env.SIZES ? process.env.SIZES.split(',') : Object.keys(ALL_SIZES)) as SizeKey[]
const ONLY = process.env.ONLY || ''

test.skip(!process.env.RESPONSIVE, 'set RESPONSIVE=1')
test.describe.configure({ mode: 'serial' })
test.use({ deviceScaleFactor: 1 })

async function settle(page: Page): Promise<void> {
  await page.waitForLoadState('networkidle')
  await page.evaluate(() => document.fonts.ready)
  await page.addStyleTag({ content: '*, *::before, *::after { caret-color: transparent !important; transition: none !important; animation-duration: 0s !important; animation-delay: 0s !important; }' })
  await page.waitForTimeout(250)
}

async function shot(page: Page, size: SizeKey, name: string, full = true): Promise<void> {
  await settle(page)
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  if (overflow > 0) console.warn(`[responsive] ${size}/${name}: horizontal overflow ${overflow}px`)
  await page.screenshot({ path: `${OUT}/${size}/${name}.png`, fullPage: full })
}

async function visit(page: Page, size: SizeKey, path: string, name: string): Promise<void> {
  await page.goto(path)
  await shot(page, size, name)
}

for (const size of SIZES) {
  test.describe(size, () => {
    test.use({ viewport: ALL_SIZES[size] })

    test('anon', async ({ page }) => {
      test.skip(!!ONLY && ONLY !== 'anon')
      await visit(page, size, '/', 'anon-landing')
      await visit(page, size, '/barn', 'anon-pair')
      await visit(page, size, '/installer', 'anon-install')
      await visit(page, size, '/invite/not-a-real-token', 'anon-invite')
    })

    test('parent', async ({ page }) => {
      test.skip(!!ONLY && ONLY !== 'parent')
      await page.clock.install()
      await loginViaUi(page, 'parent-anna')
      await page.goto('/')
      await expect(page.getByTestId('train-now')).toBeVisible()
      await shot(page, size, 'parent-home')
      await page.getByTestId('log-pas').click()
      await expect(page.getByTestId('log-save')).toBeVisible()
      await shot(page, size, 'parent-log', false)
      await page.keyboard.press('Escape')

      await visit(page, size, '/traen', 'parent-train-picker')
      await page.goto('/traen/a?min=9')
      await shot(page, size, 'parent-train-intro')
      await page.getByTestId('train-start').click()
      await page.clock.runFor(79_000)
      await expect(page.locator('.train-run[data-step="work"]')).toBeVisible()
      await shot(page, size, 'parent-train-running', false)
      await page.clock.runFor(22_000)
      await expect(page.locator('.train-run[data-step="switch"]')).toBeVisible()
      await shot(page, size, 'parent-train-switch', false)

      await visit(page, size, '/pas', 'parent-exercises')
      await visit(page, size, '/pas/a', 'parent-pas-a')
      await visit(page, size, '/pas/a/planke', 'parent-exercise')
      await visit(page, size, '/sokort', 'parent-chart')
      await visit(page, size, '/maerker', 'parent-badges')
      await visit(page, size, '/familie', 'parent-family')
      await visit(page, size, '/indstillinger', 'parent-settings')
      await visit(page, size, '/feedback', 'parent-feedback')
      await visit(page, size, '/fejl', 'parent-bug')
      await visit(page, size, '/hjaelp', 'parent-help')
      await visit(page, size, '/velkommen', 'parent-onboarding')

      await page.goto('/')
      await expect(page.getByTestId('train-now')).toBeVisible()
      const more = page.getByRole('button', { name: /Mere|More/ }).first()
      if (await more.isVisible()) {
        await more.click()
        await shot(page, size, 'parent-menu', false)
        await page.keyboard.press('Escape')
      }
    })

    test('child', async ({ page }) => {
      test.skip(!!ONLY && ONLY !== 'child')
      await loginViaUi(page, 'child-ida')
      await page.goto('/')
      await expect(page.getByTestId('train-now')).toBeVisible()
      await shot(page, size, 'child-home')
      await visit(page, size, '/sokort', 'child-chart')
      await visit(page, size, '/maerker', 'child-badges')
      await visit(page, size, '/hjaelp', 'child-help')
    })

    test('admin', async ({ page }) => {
      test.skip(!!ONLY && ONLY !== 'admin')
      await loginViaUi(page, 'admin-alice')
      await visit(page, size, '/hjaelp', 'admin-user-mode-help')
      for (const [path, name] of [['/admin', 'admin-menu'], ['/admin/tid', 'admin-time'], ['/admin/tur', 'admin-tour'], ['/admin/invitationer', 'admin-invites'], ['/admin/pilot', 'admin-pilot'], ['/dev/login', 'dev-login'], ['/dev/ui', 'dev-ui']]) {
        await visit(page, size, path, name)
      }
    })
  })
}
