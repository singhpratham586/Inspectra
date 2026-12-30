import { expect, test } from '@playwright/test'
import type { State } from '../src/types'

test('train exclusively on a private folder, check validation and inspect an unseen upload', async ({
  page,
}) => {
  test.setTimeout(220000)
  const state = async (): Promise<State> => {
    const result = await page.request.get('/api/state')
    expect(result.ok()).toBeTruthy()
    return result.json()
  }
  const initial = await state()
  test.skip(!initial.workspace.training, 'This host has disabled training')
  expect(initial.workspace.demo).toBeTruthy()
  expect(initial.datasets).toHaveLength(0)
  await page.goto('/app/training')
  await page.getByRole('button', { name: 'Upload dataset' }).click()
  await page.getByLabel('Dataset name').fill('Relay housings')
  await page.getByRole('button', { name: 'Create dataset' }).click()
  await expect(page.getByRole('button', { name: 'Freeze dataset' })).toBeDisabled()
  // Generate images independently of the benchmark. Seventeen files span two batches.
  const captures = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 160
    canvas.height = 112
    const ctx = canvas.getContext('2d')!
    return Array.from({ length: 20 }, (_, i) => {
      ctx.fillStyle = '#202125'
      ctx.fillRect(0, 0, 160, 112)
      ctx.fillStyle = 'rgb(' + [142 + i, 150 + i, 155 + i].join(',') + ')'
      ctx.fillRect(20, 18, 120, 76)
      ctx.fillStyle = '#313131'
      ctx.fillRect(42, 38, 76, 34)
      if (i >= 17) ctx.fillRect(80 + i, 18, 6, 24)
      return canvas.toDataURL('image/png').split(',')[1]
    })
  })
  const files = captures.map((data, i) => ({
    buffer: Buffer.from(data, 'base64'),
    mimeType: 'image/png',
    name: 'capture-' + i + '.png',
  }))
  await page.getByLabel('Normal images', { exact: true }).setInputFiles(files.slice(0, 17))
  await expect(page.getByText(/Normal images · 17 saved/)).toBeVisible({ timeout: 60000 })
  await page.getByLabel('Validation defects', { exact: true }).setInputFiles(files.slice(17, 19))
  await expect(page.getByText(/Validation defects · 2 saved/)).toBeVisible({ timeout: 30000 })
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('button', { name: 'Freeze dataset' }).click()
  await page.getByRole('button', { name: 'Confirm split' }).click()
  await expect(page.getByText('Frozen', { exact: true })).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: 'Train on dataset' }).click()
  const dataset = (await state()).datasets[0]
  expect(dataset.frozen).toBe(true)
  expect(dataset.items.filter((i) => i.split === 'train')).toHaveLength(13)
  await expect(page.getByLabel('Training dataset')).toHaveValue(dataset.id)
  await page.getByLabel('Method').selectOption('recon')
  await page.getByRole('button', { name: 'Start training' }).click()
  await expect(page.locator('.cx-tag').filter({ hasText: /^(Completed|Failed)$/ })).toHaveText('Completed', {
    timeout: 130000,
  })
  await page.reload()
  const done = await state()
  const model = done.models.find((m) => m.id === done.jobs[0].model)!
  expect(model).toMatchObject({
    custom: true,
    dataset: dataset.id,
    dataset_hash: dataset.sha256,
    calibration: 'labelled',
    train_count: 13,
    references: [],
    test: null,
  })
  expect(model.validation.n).toBe(6)
  expect(model.losses.length).toBe(18)
  expect(model.validation.f1).not.toBeNull()
  await page.getByRole('button', { name: 'View registry' }).click()
  await page.getByRole('button', { name: 'View validation' }).click()
  await expect(page.getByText('Private validation', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Inspect with model' }).click()
  await expect(page.getByLabel('Inspection model')).toHaveValue(model.id)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  const held = model.validation.rows.find((row) => row.label === 'defect')!
  await page.getByLabel('Specimen', { exact: true }).selectOption(held.id)
  const run = page.getByRole('button', { name: 'Run inspection' })
  await run.click()
  await expect(page.locator('.reading')).toContainText(held.score.toFixed(3))
  await expect(page.getByRole('img', { name: /Anomaly map/ })).toBeVisible()
  await page.locator('input[type=file]').setInputFiles(files[19])
  const uploading = page.waitForResponse((r) => r.url().endsWith('/api/upload'))
  await run.click()
  const response = await uploading
  expect(response.ok()).toBeTruthy()
  expect(await response.json()).toMatchObject({ model: model.id, digest: model.sha256, sample: 'upload' })
  const final = await state()
  expect(final.workspace.active).toBe(initial.workspace.active)
  expect(final.workspace.id).toBe(initial.workspace.id)
  expect((await page.request.post('/api/reset', { data: {} })).ok()).toBeTruthy()
  expect((await state()).datasets).toHaveLength(0)
})
