import { useState } from 'react'
import { LockKeyhole, RotateCcw, SlidersHorizontal } from 'lucide-react'
import type { Metrics, Model, PageProps } from '../types'
import { Card, Empty, Readings, Tabs, fixed, pct } from './kit'
import { atThreshold, precisionRecall } from './metrics'
import './evaluation.css'

type Split = 'validation' | 'locked test'
type Counts = ReturnType<typeof atThreshold>
const tones = ['var(--cx-brand)', 'var(--cx-review)']

function Comparison({ a, b, tuned, thresholds, split }: {
  a: Model, b: Model, tuned: Counts[], thresholds: number[], split: Split
}) {
  const key = split === 'validation' ? 'validation' : 'test'
  return <Card title="Performance" right={<span className="cx-tagline">Image level · {key}</span>}>
    <div className="cx-table">
      <table>
        <thead><tr><th>Metric</th>
          {[a, b].map((m, i) => <th key={m.id} style={{color:tones[i]}}>{m.id}</th>)}
        </tr></thead>
        <tbody>
          <tr><td>Threshold</td>{thresholds.map((t, i) => <td key={i}>{fixed(t, 4)}</td>)}</tr>
          {(['precision', 'recall', 'f1', 'fpr', 'fnr', 'review_rate'] as const).map((field, i) =>
            <tr key={field}>
              <td>{['Precision', 'Recall', 'F1', 'False positive', 'False negative', 'Review rate'][i]}</td>
              {tuned.map((t, j) => <td key={j}>{[a,b][j].calibration === 'normal' && !['fpr', 'review_rate'].includes(field) ? '—' : pct(t[field])}</td>)}
            </tr>
          )}
          {(['auroc','ap','iou'] as const).map((field, i) =>
            <tr key={field}><td>{['AUROC', 'Average precision', 'Mask IoU'][i]}</td>
              {[a,b].map(m => <td key={m.id}>{fixed(m[key]?.[field])}</td>)}
            </tr>
          )}
        </tbody>
      </table>
    </div>
    <p>Reviews stay in the confusion matrix. The review rate counts scores within ±0.03 of the threshold. Mask IoU uses the registered spatial cutoff.</p>
  </Card>
}

function Curve({ models, tuned }: { models: Model[], tuned: Counts[] }) {
  const x = (r: number) => 46 + r * 318
  const y = (p: number) => 18 + (1-p) * 206
  return <Card title="Precision–recall" right={<span className="cx-tagline">Validation</span>}>
    <svg role="img" className="cx-curve" viewBox="0 0 392 268" aria-label="Validation precision versus recall. Markers follow the selected thresholds. Exact values appear in Performance.">
      {[0,.25,.5,.75,1].map(t => <g key={t}>
        <path d={`M ${x(t)} 18 V224 M46 ${y(t)} H364`} stroke="var(--cx-line)" strokeDasharray="3 3"/>
        <text x={x(t)} y="242">{t * 100}</text>
        <text x="36" y={y(t)+4} textAnchor="end">{t * 100}</text>
      </g>)}
      <text x="205" y="263">Recall (%)</text>
      <text transform="translate(10,121) rotate(-90)">Precision (%)</text>
      {models.map((m, i) => {
        const points = precisionRecall(m.validation.rows)
        const { recall, precision } = tuned[i]
        return <g key={m.id} stroke={tones[i]}>
          <polyline points={points.map(p => x(p.recall) + ',' + y(p.precision)).join(' ')}
            strokeWidth="2" strokeDasharray={i ? '5 3' : undefined} fill="none"/>
          <circle cx={x(recall)} cy={y(precision)} r={i ? 4 : 6} strokeWidth="2" fill="var(--cx-bg)">
            <title>{m.id} · Precision {pct(precision)} · Recall {pct(recall)}</title>
          </circle>
        </g>
      })}
    </svg>
    <div className="cx-actions">
      {models.map((m,i) => <code key={m.id} style={{color:tones[i]}}>{i ? '┄┄ ' : '━━ '}{m.id}</code>)}
    </div>
    <p>Each point uses a distinct score cutoff. Lowering the threshold usually catches more defects and sends more acceptable parts to inspection.</p>
  </Card>
}

function Matrix({ counts, id, accent }: { counts: Counts, id: string, accent: string }) {
  const { tn, fp, fn, tp } = counts
  return <div>
    <div className="cx-row"><code style={{color: accent}}>{id}</code><small className="cx-dim">{counts.n} images</small></div>
    <table className="cx-matrix" aria-label={'Confusion matrix for ' + id}>
      <thead><tr><th>Actual ↓</th><th>Pass</th><th>Flag</th></tr></thead>
      <tbody>
        <tr><th>Normal</th><td>{tn}<small>TN</small></td><td>{fp}<small>FP</small></td></tr>
        <tr><th>Defect</th><td>{fn}<small>FN</small></td><td>{tp}<small>TP</small></td></tr>
      </tbody>
    </table>
  </div>
}

function Analysis({ model, data, threshold }: { model: Model, data: Metrics, threshold: number }) {
  if (!data.rows?.length) return null
  const classes = [...new Set(data.rows.filter(r => r.y).map(r => r.label))]
  const examples = data.rows.filter(r => (r.score >= threshold) !== Boolean(r.y))
  return <div className="cx-stack">
    <code>{model.id}</code>
    {classes.map(label => {
      const all = data.rows.filter(r => r.label === label)
      const hits = all.filter(r => r.score >= threshold).length
      return <div className="cx-row" key={label}>
        <span>{label}</span><span>{hits} / {all.length} detected · {pct(hits / all.length)}</span>
      </div>
    })}
    <details>
      <summary>Incorrect predictions ({examples.length})</summary>
      {examples.length === 0 ? <p>No errors at this cutoff on this split.</p> :
        <div className="cx-list">{examples.map(row =>
          <div className="cx-row" key={row.id}>
            <code>{row.id} · {row.label}</code>
            <small className="cx-warn">{row.y ? 'Miss' : 'False alarm'} · {fixed(row.score)}</small>
          </div>
        )}</div>
      }
    </details>
  </div>
}

function PrivateReport({item, threshold, go}: {item: Model, threshold: number, go: PageProps['go']}) {
  const m = atThreshold(item.validation.rows, threshold)
  return <Card title={item.dataset_name} right={<span className="cx-tagline">Private validation</span>}>
    <code>{item.id}</code>
    <Readings items={[
      ['Validation images', m.n], ['False alarms', m.fp + ' / ' + (m.fp + m.tn)],
      ['False positive rate', pct(m.fpr)], ['Cutoff', fixed(threshold, 4)],
    ]}/>
    {item.calibration === 'normal' ? <p>Validation contains only normal images. Measuring precision, recall and F1 requires labelled defects.</p> : <>
      <Readings items={[[ 'Precision', pct(m.precision) ], ['Recall', pct(m.recall)], ['F1', pct(m.f1)]]}/>
      <Matrix counts={m} id={item.id} accent={tones[0]}/>
    </>}
    <Analysis model={item} data={item.validation} threshold={threshold}/>
    <div className="cx-actions">
      <button className="btn small" onClick={() => go('/app/inspect?model=' + item.id)}>Inspect with model</button>
      <button className="btn small" onClick={() => go('/app/training?dataset=' + item.dataset)}>Train another version</button>
    </div>
  </Card>
}

export default function Evaluation({ state, model, go }: PageProps) {
  const target = new URLSearchParams(location.search).get('model')
  const initial = state.models.find(m => m.id === target) ?? model
  const [split, setSplit] = useState<Split>('validation')
  const [left, setLeft] = useState(initial.id)
  const [right, setRight] = useState(state.models.find(m => m.id !== initial.id && m.dataset === initial.dataset)?.id ?? '')
  const [cuts, setCuts] = useState<Record<string, number>>({})
  const locked = split === 'locked test'
  const a = state.models.find(m => m.id === left) ?? model
  const b = state.models.find(m => m.id === right && right !== a.id) ?? state.models.find(m => m.id !== a.id)
  if (!b) return <Empty>Register a second model to compare results.</Empty>
  const models = [a, b]
  const scores = models.map(m => locked ? m.test : m.validation)
  const thresholds = models.map(m => locked ? m.threshold : cuts[m.id] ?? m.threshold)
  function choose(i: number, id: string) {
    if (id === models[1 - i].id) {
      setLeft(b!.id)
      setRight(a.id)
    } else if (i === 0) setLeft(id)
    else setRight(id)
  }
  const dataReady = scores.every(s => s && (locked || s.rows?.length))
  const comparable = dataReady && a.dataset === b.dataset && scores[0]?.n === scores[1]?.n &&
    (locked || scores[0]!.rows.every((row, i) => row.id === scores[1]!.rows[i]?.id))
  const counts: Counts[] = comparable
    ? scores.map((s, i) => locked ? s! as Counts : atThreshold(s!.rows, thresholds[i]))
    : []
  return <>
    <Card title={locked ? <span className="cx-actions"><LockKeyhole size={17}/>Frozen report</span> :
      <span className="cx-actions"><SlidersHorizontal size={17}/>Threshold explorer</span>}
      right={<Tabs value={split} options={['validation', 'locked test']} onPick={setSplit} label="Evaluation split"/>}>
      <div className="cx-cols">
        {models.map((m, i) => <div key={i} className="cx-stack">
          <label className="cx-field">
            <span style={{color: tones[i]}}>Model {i === 0 ? 'A' : 'B'}</span>
            <select value={m.id} onChange={e => choose(i, e.target.value)}>
              {state.models.map(item => <option key={item.id} value={item.id}>{item.dataset_name ?? item.stage} · {item.id}</option>)}
            </select>
          </label>
          <div>
            <div className="cx-row">
              <span>Threshold <code>{fixed(thresholds[i], 4)}</code></span>
              {locked ? <small className="cx-dim">Frozen</small> :
                <button className="btn small" disabled={thresholds[i] === m.threshold}
                  onClick={() => setCuts({ ...cuts, [m.id]: m.threshold })}>
                  <RotateCcw size={13}/> Reset
                </button>}
            </div>
            {!locked && <input type="range" min="0" max="1" step="0.0001" value={thresholds[i]}
              style={{accentColor: tones[i]}} aria-label={m.id + ' validation threshold'}
              onChange={e => setCuts({ ...cuts, [m.id]: e.target.valueAsNumber })}/>}
          </div>
        </div>)}
      </div>
      <p>{a.custom || b.custom ? 'Private validation' : state.dataset.name + ' · Synthetic'} · {locked ?
        'Final results use the thresholds frozen before test. New candidates may have validation results only.' :
        'Cached validation scores. These cutoffs only affect this comparison. Predictions and model settings stay unchanged.'}</p>
    </Card>
    {!dataReady ? <Empty>Evaluation unavailable for this selection. Choose another version or split.</Empty> :
      !comparable ? <>
        <Empty>Choose two models trained on the same dataset to compare their validation scores.</Empty>
        {models.map((item,i) => item.custom && <PrivateReport key={item.id} item={item} threshold={thresholds[i]} go={go}/>)}
      </> : a.calibration === 'normal' ? <div className="cx-cols">
        {models.map((item,i) => <PrivateReport key={item.id} item={item} threshold={thresholds[i]} go={go}/>)}
      </div> : <>
        <div className="cx-cols">
          <Comparison a={a} b={b} split={split} tuned={counts} thresholds={thresholds}/>
          <div className="cx-stack">
            <Card title="Confusion matrices" right={<span className="cx-tagline">Predicted →</span>}>
              {models.map((m, i) => <Matrix key={m.id} id={m.id} counts={counts[i]} accent={tones[i]}/>)}
              <p>FN counts missed defects. FP counts normal parts flagged as defective.</p>
            </Card>
          </div>
        </div>
        <div className={locked ? 'cx-stack' : 'cx-cols'}>
          {!locked && <Curve models={models} tuned={counts}/>}
          {scores.every(s => s?.rows?.length) && <Card title="Recall by defect">
            {models.map((m, i) => <Analysis key={m.id} model={m} data={scores[i]!} threshold={thresholds[i]}/>)}
            <p>Counts cover only this split. Small groups may give unstable rates.</p>
          </Card>}
        </div>
      </>}
  </>
}
