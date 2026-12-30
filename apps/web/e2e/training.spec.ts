import { expect, test } from '@playwright/test'
import type { Inspection, State } from '../src/types'

test('train a reconstruction model, reload its artifact and serve a recorded inspection', async ({
  page,
}) => {
  test.setTimeout(240_000)
  const workspace = async (): Promise<State> => {
    const res = await page.request.get('/api/state')
    expect(res.ok()).toBeTruthy()
    return res.json()
  }
  const before = await workspace()
  await page.goto('/app/training')
  await page.getByLabel('Method').selectOption('recon')
  const launch = page.getByRole('button', { name: 'Start training' })
  if (!before.workspace.training) {
    await expect(launch).toBeDisabled()
    await expect(page.getByText(/Training is disabled/)).toBeVisible()
    return
  }
  const seconds = before.workspace.training_mode === 'request' ? 90 : 180
  await expect(page.getByText(seconds + ' s per attempt')).toBeVisible()
  const accepted = page.waitForResponse((r) => r.url().endsWith('/api/train'))
  await launch.click()
  const submitted = await accepted
  expect(submitted.status()).toBe(202)
  const { id } = await submitted.json()
  await expect(page.getByText(id, { exact: true })).toBeVisible()
  await page.reload()
  const task = page.locator('.cx-card').filter({ has: page.getByText(id, { exact: true }) })
  await expect(task.getByText(/^(Completed|Failed)$/)).toHaveText('Completed', {
    timeout: (seconds + 15) * 1000,
  })
  const finished = await workspace()
  const job = finished.jobs.find((item) => item.id === id)!
  const model = finished.models.find((item) => item.id === job.model)!
  expect(model.method).toBe('recon')
  expect(model.stage).toBe('candidate')
  expect(model.losses.length).toBe(model.config.epochs)
  expect(model.fit_seconds).toBeGreaterThan(0)
  expect(model.train_count).toBe(before.dataset.counts.train + before.references.length)
  await expect(task).toContainText((model.validation.f1! * 100).toFixed(1) + '%')
  await expect(task).toContainText(model.fit_seconds.toFixed(2) + ' s')
  await page.setViewportSize({ width: 390, height: 870 })
  await expect(task.getByRole('button', { name: 'Inspect with model' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await task.getByRole('button', { name: 'View registry' }).click()
  await expect(page.locator('.cx-card h2').first()).toHaveText(model.id)
  await page.goBack()
  await task.getByRole('button', { name: 'Inspect with model' }).click()
  await expect(page.getByLabel('Inspection model')).toHaveValue(model.id)
  await page.reload()
  await expect(page.getByLabel('Inspection model')).toHaveValue(model.id)
  await page.getByLabel('Specimen', { exact: true }).selectOption('scratch')
  const serving = page.waitForResponse((r) => r.url().endsWith('/api/inspect'))
  await page.getByRole('button', { name: 'Run inspection' }).click()
  const reply = await serving
  expect(reply.ok()).toBeTruthy()
  const result: Inspection = await reply.json()
  expect(result.model).toBe(model.id)
  expect(result.threshold).toBe(model.threshold)
  await expect(page).toHaveURL(new RegExp('inspect\\?id=' + result.id))
  await page.reload()
  await expect(page.locator('.reading')).toContainText(model.id)
  await expect(page.locator('.reading')).toContainText(result.score.toFixed(3))
  await expect(page.getByRole('img', { name: /Anomaly map/ })).toBeVisible()
  const after = await workspace()
  expect(after.workspace.active).toBe(before.workspace.active)
  expect(after.inspections.find((i) => i.id === result.id)).toMatchObject({
    score: result.score,
    threshold: model.threshold,
    model: model.id,
    decision: result.decision,
  })
  if (after.workspace.demo) {
    const cleared = await page.request.post('/api/reset', { data: {} })
    expect(cleared.ok()).toBeTruthy()
    expect((await workspace()).workspace.id).not.toBe(after.workspace.id)
  }
})
