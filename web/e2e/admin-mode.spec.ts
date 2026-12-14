// Admin mode vs user mode (ADR-023): an admin sees the app exactly as an ordinary user does until
// they switch, and the admin frame never leaks into user screens.
import { expect, test } from '@playwright/test'
import { loginViaUi } from './helpers'

const ADMIN_LINKS = ['/admin', '/admin/pilot', '/admin/tur', '/admin/invitationer', '/admin/tid', '/dev/login', '/dev/ui']

async function openMenuIfPhone(page: import('@playwright/test').Page): Promise<void> {
  // On a phone the items live in the "Mere" sheet; from 600 px the sidebar shows them.
  if ((page.viewportSize()?.width ?? 0) < 1024) await page.locator('.tabbar button.tab, .snav__more').filter({ visible: true }).first().click()
}

test.describe('desktop', () => {
  test.use({ viewport: { width: 1440, height: 900 }, hasTouch: false })

  test('admin in user mode sees no admin items; switch, ADMIN frame, and back', async ({ page }) => {
    await loginViaUi(page, 'admin-alice')
    await page.goto('/hjaelp') // a user screen
    // User mode: no time bar, no admin/dev links anywhere in the frame, no ADMIN strip.
    await expect(page.locator('.timebar')).toHaveCount(0)
    await expect(page.getByTestId('admin-bar')).toHaveCount(0)
    for (const href of ADMIN_LINKS) await expect(page.locator(`nav a[href="${href}"]`)).toHaveCount(0)
    // The only trace: "Skift til admin" at the bottom of the sidebar.
    const toAdmin = page.locator('nav.snav').getByRole('button', { name: 'Skift til admin' })
    await expect(toAdmin).toBeVisible()
    await toAdmin.click()

    // Admin mode: ADMIN strip, admin navigation with the admin items only.
    await expect(page).toHaveURL(/\/admin$/)
    await expect(page.getByTestId('admin-bar')).toContainText('ADMIN')
    const nav = page.locator('nav.snav')
    for (const name of ['Pilotstatus', 'Ture', 'Invitationer', 'Tid og jobs', 'Skift testperson', 'UI-katalog', 'Tilbage til appen']) {
      await expect(nav.getByText(name, { exact: true })).toBeVisible()
    }
    await expect(nav.getByText('Søkort')).toHaveCount(0)
    await expect(nav.getByText('Mærker')).toHaveCount(0)
    await nav.getByRole('link', { name: 'Tid og jobs' }).click()
    await expect(page.getByTestId('admin-time')).toContainText('Den falske tid gælder også')

    // Back: user mode again, nothing admin left.
    await page.getByTestId('leave-admin').click()
    await expect(page.getByTestId('admin-bar')).toHaveCount(0)
    await expect(page).not.toHaveURL(/\/admin/)
    await expect(page.locator('nav.snav a[href="/admin/pilot"]')).toHaveCount(0)
    await page.reload()
    await expect(page.getByTestId('admin-bar')).toHaveCount(0)
  })

  test('opening an admin route directly switches to admin mode', async ({ page }) => {
    await loginViaUi(page, 'admin-alice')
    await page.goto('/admin/pilot')
    await expect(page.getByTestId('admin-bar')).toBeVisible()
    await page.reload()
    await expect(page.getByTestId('admin-bar')).toBeVisible() // stays on after a reload
  })

  test('a plain parent never sees "Skift til admin" and cannot reach admin screens', async ({ page }) => {
    await loginViaUi(page, 'parent-anna')
    await page.goto('/hjaelp')
    await expect(page.getByText('Skift til admin')).toHaveCount(0)
    await expect(page.getByTestId('admin-bar')).toHaveCount(0)
    await page.goto('/admin/pilot')
    await expect(page).not.toHaveURL(/\/admin/)
    await expect(page.getByTestId('admin-bar')).toHaveCount(0)
  })
})

test.describe('phone', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('admin on a phone: menu offers Skift til admin; admin tab bar has the admin items', async ({ page }) => {
    await loginViaUi(page, 'admin-alice')
    await page.goto('/hjaelp')
    await expect(page.locator('.timebar')).toHaveCount(0)
    await openMenuIfPhone(page)
    await page.getByRole('dialog').getByRole('button', { name: 'Skift til admin' }).click()
    await expect(page.getByTestId('admin-bar')).toContainText('ADMIN')
    const tabs = page.locator('nav.tabbar')
    for (const name of ['Pilotstatus', 'Ture', 'Invitationer', 'Tid og jobs']) await expect(tabs.getByText(name, { exact: true })).toBeVisible()
    await openMenuIfPhone(page)
    await expect(page.getByRole('dialog').getByText('Skift testperson')).toBeVisible()
    await page.getByRole('dialog').getByRole('button', { name: 'Tilbage til appen' }).click()
    await expect(page.getByTestId('admin-bar')).toHaveCount(0)
  })
})
