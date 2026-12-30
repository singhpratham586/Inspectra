import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import type { State } from '../src/types'

// Each test receives its own cookie jar. Never substitute mocked model responses.
async function state(page: Page): Promise<State> {
  const res = await page.request.get('/api/state')
  expect(res.ok()).toBeTruthy()
  return res.json()
}

async function submit(page: Page, endpoint: string, data: object) {
  const res = await page.request.post('/api/' + endpoint, {data})
  expect(res.ok(), await res.text()).toBeTruthy()
  return res.json()
}

test('native layers move together and feedback survives a reload', async ({page}) => {
  await state(page)
  const item = await submit(page, 'inspect', {sample:'scratch'})
  await page.goto('/app/review?id=' + item.id)
  await page.getByRole('button',{name:'Split',exact:true}).click()
  const handle = page.getByRole('slider',{name:'Original and heatmap divider'})
  await expect(handle).toBeVisible()
  const lab = page.locator('.lab-stage')
  await lab.scrollIntoViewIfNeeded()
  const box = (await lab.boundingBox())!
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 4, box.y + box.height / 2, {steps: 6})
  await page.mouse.up()
  await expect(handle).toHaveAttribute('aria-valuenow','25')
  await handle.press('ArrowRight')
  await expect(handle).toHaveAttribute('aria-valuenow','26')
  await page.getByRole('button',{name:'Zoom in'}).click()
  const view = page.locator('.lab-view')
  const image = lab.getByRole('img',{name:/Original inspection/})
  const heatmap = lab.getByRole('img',{name:/Anomaly map/})
  const start = (await image.boundingBox())!
  await view.press('ArrowDown')
  const end = (await image.boundingBox())!
  expect(end.y).toBeLessThan(start.y)
  expect(await heatmap.boundingBox()).toEqual(end)
  await page.getByRole('slider',{name:'Heatmap opacity'}).press('Home')
  await expect(heatmap).toHaveCSS('opacity','0')
  await page.getByRole('button',{name:'Fail',exact:true}).click()
  const reason = 'Visible scratch near the upper right bolt hole'
  await page.getByLabel('Reason for decision').fill(reason)
  await page.getByRole('button',{name:'Save decision'}).click()
  await expect(page.getByText('Decision recorded in activity.')).toBeVisible()
  await page.reload()
  await expect(page.getByText(reason,{exact:true})).toBeVisible()
  await page.goto('/app/activity')
  await page.getByLabel('Search history').fill(reason)
  await expect(page.locator('.cx-timeline details')).toHaveCount(1)
  await page.locator('.cx-timeline summary').click()
  await expect(page.locator('.cx-timeline')).toContainText(item.id)
})

test('validation cutoffs leave test measurements and serving thresholds unchanged', async ({page}) => {
  const before = await state(page)
  const model = before.models.find(m => m.id === before.workspace.active)!
  await page.goto('/app/evaluation')
  const slider = page.getByRole('slider',{name:model.id + ' validation threshold'})
  await slider.press('Home')
  const matrix = page.getByRole('table',{name:'Confusion matrix for ' + model.id})
  await expect(matrix.getByRole('cell',{name:/FP$/})).toContainText(String(model.validation.tn + model.validation.fp))
  await page.getByRole('button',{name:'Locked test'}).click()
  await expect(slider).toHaveCount(0)
  await expect(matrix.getByRole('cell',{name:/FP$/})).toContainText(String(model.test!.fp))
  const current = (await state(page)).models.find(m => m.id === model.id)!
  expect(current.threshold).toBe(model.threshold)
  expect(current.test).toEqual(model.test)
})

test('owner can compare a shadow, approve a validated candidate and roll back', async ({page}) => {
  const {workspace,models} = await state(page)
  const next = models.find(m => m.stage === 'candidate' && m.eligible)!
  await page.goto('/app/models')
  await page.getByRole('button',{name:'Run in shadow'}).click()
  await expect(page.getByRole('button',{name:'Stop shadow'})).toBeVisible()
  const item = await submit(page,'inspect',{sample:'dent'})
  expect(item.model).toBe(workspace.active)
  expect(item.shadow.model).toBe(next.id)
  await page.getByRole('button',{name:'Promote',exact:true}).click()
  expect((await state(page)).workspace.active).toBe(workspace.active)
  await page.getByRole('button',{name:'Approve promotion'}).click()
  await page.getByRole('button',{name:'Roll back'}).click()
  expect((await state(page)).workspace.active).toBe(next.id)
  await page.getByRole('button',{name:'Confirm rollback'}).click()
  await expect.poll(async () => (await state(page)).workspace.active).toBe(workspace.active)
})

test('shifted frames link sensor evidence to a model decision', async ({page}) => {
  await state(page)
  await submit(page,'stream',{action:'step',shift:true})
  const snapshot = await state(page)
  await page.goto('/app/monitoring')
  await expect(page.getByText('Insufficient evidence',{exact:true})).toBeVisible()
  await page.getByRole('button',{name:'Investigate evidence'}).click()
  await page.getByRole('button',{name:'Find procedure'}).first().click()
  await expect(page.getByRole('searchbox',{name:'Search procedures'})).toHaveValue('OPT-01')
  await page.getByRole('button',{name:'Filter to 1 frame'}).first().click()
  await page.locator('.cx-evidence button').first().click()
  await expect(page).toHaveURL(new RegExp('review\\?id=' + snapshot.inspections[0].id))
})

test('dataset review, import validation, role preview and reset only touch this session', async ({page}) => {
  const before = await state(page)
  await page.goto('/app/datasets')
  await page.getByRole('button',{name:'Validation',exact:true}).click()
  await page.getByLabel('Filter specimens by label').selectOption('dent')
  await expect(page.locator('.cx-specimens button').first()).toContainText('Dent')
  const file = await page.request.get('/api/samples/normal')
  await page.getByLabel('Validate a single image').setInputFiles({
    name:'normal.png',mimeType:'image/png',buffer:await file.body(),
  })
  await expect(page.getByText('Valid PNG')).toBeVisible()
  expect((await state(page)).references).toHaveLength(0)
  await page.goto('/app/settings')
  const role = page.getByLabel('Preview demo role')
  await role.selectOption('viewer')
  await expect(page.getByLabel('Station name')).toBeDisabled()
  await role.selectOption('owner')
  await expect(page.getByLabel('Station name')).toBeEnabled()
  await page.getByRole('button',{name:'Reset demo'}).click()
  await page.getByRole('button',{name:'Delete my demo'}).click()
  await expect(page).toHaveURL(/app\/overview$/)
  expect((await state(page)).workspace.id).not.toBe(before.workspace.id)
})

test('training respects the host capability and records a new candidate when enabled', async ({page}) => {
  test.setTimeout(210_000)
  const snapshot = await state(page)
  await page.goto('/app/training')
  const launch = page.getByRole('button',{name:'Start fitting'})
  if (!snapshot.workspace.training) {
    await expect(launch).toBeDisabled()
    await expect(page.getByText(/Training is disabled/)).toBeVisible()
    return
  }
  const accepted = page.waitForResponse(response => response.url().endsWith('/api/train'))
  await launch.click()
  expect((await accepted).status()).toBe(202)
  await expect(page.getByRole('button',{name:'View registry'})).toBeVisible({timeout:195_000})
  const finished = await state(page)
  expect(finished.workspace.active).toBe(snapshot.workspace.active)
  expect(finished.jobs[0].status).toBe('completed')
  const candidate = finished.models.find(m => m.id === finished.jobs[0].model)!
  expect(candidate.stage).toBe('candidate')
  expect(candidate.validation.n).toBe(finished.dataset.counts.validation)
  expect(candidate.test).toBeFalsy()
  if (finished.workspace.demo) {
    const reset = await page.request.post('/api/reset', {data:{}})
    expect(reset.ok()).toBeTruthy()
  }
})

test('all console routes fit the supported viewports', async ({page}) => {
  test.setTimeout(120_000)
  await state(page)
  await submit(page, 'inspect', {sample:'blur'})
  for (const route of ['datasets','training','models','evaluation','review','monitoring','investigate','activity','settings']) {
    await page.goto('/app/' + route)
    await expect(page.locator('.cx')).toBeVisible()
    for (const width of [390,768,1280,1440]) {
      await page.setViewportSize({width,height:900})
      await page.evaluate(() => document.fonts.ready)
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      expect(overflow,route + ' at ' + width + 'px').toBeLessThanOrEqual(1)
    }
  }
})
