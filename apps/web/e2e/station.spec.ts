import { expect, test } from '@playwright/test'

test('homepage preview, specimen switch, station and walkthrough', async ({ page, baseURL }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.startsWith('/api/')) {
      expect(new URL(request.url()).origin).toBe(new URL(baseURL!).origin)
    }
  })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('See the defects')
  await page.getByRole('button', { name: 'Explore 3D' }).click()
  await expect(page.locator('.station-wrap canvas, .station-load').first()).toBeVisible()
  await page.getByRole('button', { name: '2D view' }).click()
  await page.getByRole('link', { name: 'Try an inspection' }).click()
  const lab = page.locator('#inspection')
  await expect(lab.locator('.tag')).toHaveText('Fail')
  await lab.getByRole('button', { name: 'Normal', exact: true }).click()
  await expect(lab.locator('.tag')).toHaveText('Pass')
  await lab.getByRole('button', { name: 'Blurred', exact: true }).click()
  await expect(lab.locator('.tag')).toHaveText('Review')
  const replay = page.waitForResponse((r) => r.url().endsWith('/api/preview/blur'))
  await lab.getByRole('button', { name: 'Replay inspection' }).click()
  expect((await replay).ok()).toBeTruthy()
  await page.locator('.stages button').nth(2).click()
  await expect(page.locator('.walk')).toContainText('Image score')
  await page.locator('.nodes button').nth(3).click()
  await expect(page.locator('.node-info')).toContainText('Training worker')
  await expect(page.locator('#performance tbody tr')).toHaveCount(2)
  expect(errors).toEqual([])
})

test('one click starts real jobs and pause, step and restart persist', async ({ page }) => {
  await page.goto('/')
  await page.locator('.hero-cta').getByRole('link', { name: 'Launch demo' }).click()
  const pause = page.getByRole('button', { name: 'Pause', exact: true })
  await expect(pause).toBeVisible()
  await expect(page.locator('.reading')).toBeVisible({ timeout: 25000 })
  await pause.click()
  const step = page.getByRole('button', { name: 'Step', exact: true })
  await expect(step).toBeEnabled()
  await page.getByRole('button', { name: 'Restart', exact: true }).click()
  await expect(page.locator('.control')).toContainText('0 / 120')
  for (const [index, decision] of ['Pass', 'Fail', 'Review'].entries()) {
    await expect(step).toBeEnabled()
    await step.click()
    await expect(page.locator('.reading .tag')).toHaveText(decision)
    await expect(page.locator('.control')).toContainText(index + 1 + ' / 120')
  }
  const run = await page.locator('.reading > code').textContent()
  await page.reload()
  await expect(page.locator('.reading > code')).toHaveText(run!)
  await page.getByRole('button', { name: 'Review this result' }).click()
  await expect(page.getByLabel('Reason for decision')).toBeVisible()
})

test('the inspection lab accepts real uploads and exposes an actionable image error', async ({ page }) => {
  await page.goto('/app/inspect')
  const input = page.locator('input[type=file]')
  await input.setInputFiles({
    name: 'invalid.png',
    mimeType: 'image/png',
    buffer: Buffer.from('not an image'),
  })
  await page.getByRole('button', { name: 'Run inspection' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
  const image = await page.request.get('/api/samples/scratch')
  await input.setInputFiles({ name: 'scratch.png', mimeType: 'image/png', buffer: await image.body() })
  await page.getByRole('button', { name: 'Run inspection' }).click()
  await expect(page.locator('.reading .tag')).toHaveText('Fail')
  await expect(page.locator('.lab-source')).toContainText('256 × 256')
})

test('public and operations pages fit phone, tablet and desktop', async ({ page }) => {
  test.setTimeout(90000)
  for (const route of ['/', '/app/overview', '/app/live', '/app/inspect']) {
    await page.goto(route)
    await page.locator(route === '/' ? '.hero-copy' : '.deskbody').waitFor()
    for (const width of [390, 768, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      await page.evaluate(() => document.fonts.ready)
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
        route + ' @ ' + width,
      ).toBeLessThanOrEqual(1)
    }
  }
})
