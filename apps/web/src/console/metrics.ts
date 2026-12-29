/** Interactive exploration uses validation scores only. Never prune review cases. */
export interface Observation {
  id: string
  y: number
  score: number
  label: string
}

function ratio(n: number, d: number) {
  return d ? n / d : 0
}

export function atThreshold(rows: Observation[], threshold: number, band = 0.03) {
  let tn = 0, fp = 0, fn = 0, tp = 0, uncertain = 0
  for (const { y, score } of rows) {
    if (Math.abs(score - threshold) <= band) uncertain++
    if (score >= threshold) {
      if (y) tp++
      else fp++
    } else if (y) fn++
    else tn++
  }
  return {
    n: rows.length, tn, fp, fn, tp,
    precision: ratio(tp, tp + fp),
    recall: ratio(tp, tp + fn),
    f1: ratio(2 * tp, 2 * tp + fp + fn),
    fpr: ratio(fp, tn + fp),
    fnr: ratio(fn, tp + fn),
    review_rate: ratio(uncertain, rows.length),
  }
}

export function precisionRecall(rows: Observation[]) {
  const sorted = [...rows].sort((a, b) => b.score - a.score)
  const positives = sorted.reduce((sum, row) => sum + row.y, 0)
  const points = [{ recall: 0, precision: 1 }]
  let found = 0
  sorted.forEach(({ score, y }, i) => {
    found += y
    // The threshold cannot distinguish examples with tied scores.
    if (score !== sorted[i + 1]?.score) {
      points.push({ recall: ratio(found, positives), precision: found / (i + 1) })
    }
  })
  return points
}
