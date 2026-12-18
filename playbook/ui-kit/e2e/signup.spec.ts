// The whole sign-up journey in a real browser, at phone and desktop width.
import { expect, type Page, test } from '@playwright/test'

async function noSideways(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow, 'page scrolls sideways').toBeLessThanOrEqual(0)
}

async function fillValid(page: Page, email = 'ada@example.com') {
  await page.getByLabel('Full name').fill('Ada Okafor')
  await page.getByLabel('Email').fill(email)
  await page.locator('#password').fill('violet-kettle-orbit-marmalade')
  await page.locator('#phone').fill('1512 3456789')
  await page.getByLabel('Day').fill('27')
  await page.getByLabel('Month').fill('3')
  await page.getByLabel('Year').fill('1990')
  await page.locator('#home').click()
  await page.getByRole('combobox', { name: 'Find an address' }).fill('Karl')
  await page.getByRole('option', { name: /Karl-Liebknecht-Str\. 8/ }).click()
  await page.locator('#iban').fill('de89 3704 0044 0532 0130 00')
}

test('empty submit: button stays live, summary lists every problem and links to the field', async ({ page }) => {
  await page.goto('/')
  await noSideways(page)
  const submit = page.getByRole('button', { name: 'Create account' })
  await expect(submit).toBeEnabled()
  await submit.click()
  const summary = page.getByRole('alert').filter({ hasText: 'Enter your full name' })
  await expect(summary).toBeFocused()
  for (const msg of ['Enter a password', 'Enter your phone number', 'Enter your email address', 'Enter your date of birth', 'Enter your home address', 'Enter your IBAN'])
    await expect(summary).toContainText(msg)
  await summary.getByRole('link', { name: 'Enter your IBAN' }).click()
  await expect(page.locator('#iban')).toBeFocused()
  await noSideways(page)
})

test('helpers: email typo rescue, IBAN groups + bank, under-18 refused', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Email').fill('ada@gmial.com')
  await page.getByRole('button', { name: 'ada@gmail.com' }).click()
  await expect(page.getByLabel('Email')).toHaveValue('ada@gmail.com')

  await page.locator('#iban').fill('de89370400440532013000')
  await expect(page.locator('#iban')).toHaveValue('DE89 3704 0044 0532 0130 00')
  await expect(page.getByText('✓ Commerzbank')).toBeVisible()

  await page.getByLabel('Day').fill('1')
  await page.getByLabel('Month').fill('1')
  await page.getByLabel('Year').fill(String(new Date().getFullYear() - 10))
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('You must be 18 or older').first()).toBeVisible()
})

test('address: pick from search, nothing else to type', async ({ page }) => {
  await page.goto('/')
  await page.locator('#home').click()
  await page.getByRole('combobox', { name: 'Find an address' }).fill('Lekki')
  await page.getByRole('option', { name: /Admiralty Way/ }).click()
  await expect(page.getByText(/Lekki Phase 1, Lagos, Nigeria/).first()).toBeVisible()
  await noSideways(page)
})

test('server says the email is taken → message on the field + in the focused summary', async ({ page }) => {
  await page.goto('/')
  await fillValid(page, 'taken@example.com')
  await page.getByRole('button', { name: 'Create account' }).click()
  const msg = 'That email already has an account — sign in instead'
  await expect(page.locator('#email-error')).toHaveText(msg)
  const summary = page.getByRole('alert').filter({ hasText: msg })
  await expect(summary).toBeFocused()
  await summary.getByRole('link', { name: msg }).click()
  await expect(page.getByLabel('Email')).toBeFocused()
})

test('happy path: valid form → account created, next step offered; tap targets ≥44px on phones', async ({ page }, info) => {
  await page.goto('/')
  await fillValid(page)
  if (info.project.name === 'phone-375') {
    for (const el of await page.locator('main input:visible, main button:visible').all()) {
      if (await el.evaluate((e) => !!e.closest('[aria-hidden="true"]'))) continue // honeypot: not for people
      const box = await el.boundingBox()
      expect(box?.height ?? 0, `${await el.evaluate((e) => e.outerHTML.slice(0, 80))} is too small to tap`).toBeGreaterThanOrEqual(44)
    }
  }
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Account created' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Enter the code' })).toBeVisible()
})
