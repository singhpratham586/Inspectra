// Capture only synthetic frames in a new, cookie-isolated browser.
import { chromium } from 'playwright'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
const media = fileURLToPath(new URL('../../docs/media/', import.meta.url))
const frames = fileURLToPath(new URL('../../runs/capture/', import.meta.url))
await mkdir(frames, { recursive: true })
const browser = await chromium.launch({ channel: process.env.CI ? undefined : 'chrome' })
try {
  const page = await browser.newPage({
    baseURL: process.env.BASE_URL || 'http://127.0.0.1:8000',
    reducedMotion: 'reduce',
    viewport: { width: 1440, height: 900 },
  })
  const snap = async (path) => {
    await page.evaluate(async () => {
      await document.fonts.ready
      await Promise.all(
        [...document.images]
          .filter((i) => i.getBoundingClientRect().top < innerHeight)
          .map((i) => i.decode().catch(() => {})),
      )
    })
    await page.screenshot({ path, animations: 'disabled' })
  }
  await page.goto('/')
  await page.waitForSelector('.statusline .pass')
  await page.evaluate(async () => {
    const i = new Image()
    i.src = '/station.png'
    await i.decode()
  })
  await snap(media + 'overview.png')
  for (const width of [390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 })
    await snap(frames + 'home' + width + '.png')
  }
  await page.setViewportSize({ width: 1280, height: 906 })
  await page.goto('/app/live')
  const step = page.getByRole('button', { name: 'Step', exact: true })
  await step.waitFor()
  for (let i = 1; i <= 4; i++) {
    await step.click()
    await page.getByText(i + ' / 120 frames', { exact: true }).waitFor()
    await page.locator('.lab-stage img').first().waitFor()
    await page.waitForFunction(() =>
      Array.from(document.querySelectorAll('.lab-stage img')).every(
        (el) => el.complete && el.naturalWidth > 0,
      ),
    )
    await snap(frames + 'frame' + i + '.png')
    if (i === 2) await snap(media + 'live.png')
  }
  await page.goto('/app/evaluation')
  await page.locator('.cx-card').first().waitFor()
  await snap(media + 'evaluation.png')
  await page.request.post('/api/reset', { data: {} })
} finally {
  await browser.close()
}
