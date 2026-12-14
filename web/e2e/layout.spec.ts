// Responsive layout (ADR-022), the cheap always-on part: at desktop width the side navigation
// replaces the bottom tab bar, and no key page scrolls sideways on a phone or a desktop.
// The visual check is web/e2e/responsive.spec.ts (RESPONSIVE=1).
import { expect, test, type Page } from '@playwright/test'
import { loginViaUi } from './helpers'

const ROUTES = ['/', '/sokort', '/traen', '/pas/a', '/maerker', '/familie', '/indstillinger']

async function noSideScroll(page: Page, path: string): Promise<void> {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
  const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
  expect(scroll, `${path} scrolls sideways (${scroll} > ${inner})`).toBeLessThanOrEqual(inner)
}

test.describe('desktop 1440', () => {
  test.use({ viewport: { width: 1440, height: 900 }, hasTouch: false })

  test('side navigation instead of the tab bar, no sideways scroll', async ({ page }) => {
    await loginViaUi(page, 'parent-anna')
    await page.goto('/')
    await expect(page.getByTestId('train-now')).toBeVisible()
    const nav = page.locator('nav.snav')
    await expect(nav).toBeVisible()
    await expect(page.locator('.tabbar')).toBeHidden()
    // The sidebar lists the menu items too, and marks where we are.
    await expect(nav.getByRole('link', { name: 'Familie' })).toBeVisible()
    await expect(nav.locator('a[aria-current="page"]')).toHaveAttribute('href', '/')
    // Log pas is a centred dialog, not a bottom sheet.
    await page.getByTestId('log-pas').click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    const box = (await dialog.boundingBox())!
    expect(box.y).toBeGreaterThan(0)
    expect(box.y + box.height).toBeLessThan(900)
    await page.keyboard.press('Escape')
    for (const path of ROUTES) await noSideScroll(page, path)
  })
})

test.describe('phone 390', () => {
  test('bottom tab bar, no side navigation, no sideways scroll', async ({ page }) => {
    await loginViaUi(page, 'parent-anna')
    await page.goto('/')
    await expect(page.locator('.tabbar')).toBeVisible()
    await expect(page.locator('nav.snav')).toBeHidden()
    for (const path of ROUTES) await noSideScroll(page, path)
  })
})
