// Language choice is remembered on the device: it survives login and reloads.
import { expect, test } from '@playwright/test'
import { loginViaUi } from './helpers'

test('language choice persists across login and reload', async ({ page }) => {
  await page.goto('/')
  await page.locator('.lang__opt[lang="en"]').first().click()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await loginViaUi(page, 'parent-anna')
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await page.locator('.lang__opt[lang="da"]').first().click()
  await expect(page.locator('html')).toHaveAttribute('lang', 'da')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('lang', 'da')
})

test('an implicit browser language does not overwrite the family language at login', async ({ browser }) => {
  // Accept-Language en, but the family (Anna) is da: logging in without a click must keep da.
  const ctx = await browser.newContext({ locale: 'en-GB' })
  const page = await ctx.newPage()
  await page.goto('/')
  await loginViaUi(page, 'parent-anna')
  await expect(page.locator('html')).toHaveAttribute('lang', 'da')
  await ctx.close()
})
