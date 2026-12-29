import { test } from 'node:test'
import assert from 'node:assert/strict'
import { atThreshold, precisionRecall } from './metrics.ts'

const rows = [
  { id: 'a', y: 1, score: 0.50, label: 'dent' },
  { id: 'b', y: 0, score: 0.50, label: 'normal' },
  { id: 'c', y: 0, score: 0.10, label: 'normal' },
  { id: 'd', y: 1, score: 0.28, label: 'scratch' },
]

test('a score at the threshold is positive and review coverage preserves errors', () => {
  assert.deepEqual(atThreshold(rows, 0.50), {
    n: 4, tp: 1, fp: 1, tn: 1, fn: 1,
    precision: 0.5, recall: 0.5, f1: 0.5, fpr: 0.5, fnr: 0.5, review_rate: 0.5
  })
  assert.equal(atThreshold(rows, 0.90).precision, 0)
  assert.equal(atThreshold(rows, 0.25).recall, 1)
})

test('precision–recall curve groups ties without mutating evidence', () => {
  assert.deepEqual(precisionRecall(rows), [
    { recall: 0, precision: 1 }, { recall: 0.5, precision: 0.5 },
    { recall: 1, precision: 2 / 3 }, { recall: 1, precision: 0.5 },
  ])
  assert.equal(rows[2].id, 'c')
})
