import { useState } from 'react'
import { ArrowLeftRight, ArrowRight, CheckCheck, History, Layers, Pause, ShieldCheck } from 'lucide-react'
import type { Model, PageProps } from '../types'
import { Card, Readings, Tag, fixed, method, pct } from './kit'

function RegisterEntry({ item, props }: { item: Model, props: PageProps }) {
  const { state, act, busy, go } = props
  const { workspace, reviews } = state
  const [confirm, setConfirm] = useState<'promote'|'rollback'|null>(null)
  const [result, setResult] = useState('')
  const canTest = ['owner','engineer'].includes(workspace.role)
  const canPublish = workspace.role === 'owner'
  const active = workspace.active === item.id
  const shadow = workspace.shadow === item.id
  const previous = workspace.previous === item.id
  const human = reviews.filter(review => review.model === item.id)
  async function run(action: 'promote'|'rollback'|'shadow'|'evaluate') {
    setResult('')
    setConfirm(null)
    const success = await act('/models', { action, model:item.id, approved: action === 'promote' || action === 'rollback' })
    if (success && action === 'evaluate') setResult('Validation policy checked. See activity for the recorded decision.')
  }
  return <Card title={item.id} right={<Tag value={item.stage}/>}>
    <div className="cx-row">
      <span>{method(item.method)}</span><code className="cx-dim">{item.dataset_name ?? item.dataset}</code>
    </div>
    {item.calibration === 'normal' ? <Readings items={[
      ['Train', item.train_count],
      ['Validation', item.validation.n],
      ['False alarms', item.validation.fp],
      ['Cutoff', fixed(item.threshold, 4)],
    ]}/> : <Readings items={[
      ['Validation F1', pct(item.validation.f1)],
      ['Validation recall', pct(item.validation.recall)],
      ['Cutoff', fixed(item.threshold, 4)],
      item.custom ? ['Validation AUROC', fixed(item.validation.auroc)] : ['Test AUROC', fixed(item.test?.auroc)],
    ]}/>}
    <p>{item.custom ? <Tag value="private">Private inspection</Tag> : item.eligible ?
      <Tag value="approved">Validation policy passed</Tag> :
      <Tag value="blocked">Promotion blocked</Tag>}
    </p>
    {item.custom && item.calibration === 'normal' && <p>Only normal parts were available for validation. Defect recall and F1 are unknown.</p>}
    {!item.eligible && item.blocked.map(reason => <p key={reason} className="cx-dim">{reason}</p>)}
    <details>
      <summary>Artifact · {(item.bytes / 1024).toFixed(1)} KiB · SHA-256</summary>
      <div className="cx-stack">
        <code>{item.sha256}</code><p>Preprocessing · {item.preprocess}</p>
        {item.custom && <><p>Frozen dataset · {item.dataset}</p><code>{item.dataset_hash}</code></>}
        <pre>{JSON.stringify(item.config, null, 2)}</pre>
      </div>
    </details>
    <details>
      <summary>Reviewer decisions ({human.length})</summary>
      {!human.length ? <p>No feedback for this version yet.</p> : <div className="cx-list">
        {human.map(row => <div key={row.id}>
          <div className="cx-row">
            <Tag value={row.label}/>
            <button className="btn small" onClick={() => go('/app/review?id=' + row.inspection)}>
              {row.inspection.slice(-8)} <ArrowRight size={13}/>
            </button>
          </div>
          <p>{row.reason}</p>
        </div>)}
      </div>}
    </details>
    {item.custom && workspace.role !== 'viewer' && <div className="cx-actions">
      <button className="btn primary small" onClick={() => go('/app/inspect?model=' + item.id)}>Inspect with model <ArrowRight size={14}/></button>
      <button className="btn small" onClick={() => go('/app/evaluation?model=' + item.id)}>View validation</button>
    </div>}
    {canTest && <div className="cx-actions">
      <button className="btn small" disabled={busy} onClick={() => run('evaluate')}>
        <CheckCheck size={15}/> {item.custom ? 'Recheck validation' : 'Check policy'}
      </button>
      {!item.custom && !active && <button className="btn small" disabled={busy} onClick={() => run('shadow')}>
        {shadow ? <Pause size={15}/> : <Layers size={15}/>}{shadow ? 'Stop shadow' : 'Run in shadow'}
      </button>}
      {canPublish && !item.custom && !active && (previous ?
        <button className="btn small" disabled={busy} onClick={() => setConfirm('rollback')}><History size={15}/> Roll back</button> :
        <button className="btn primary small" disabled={busy || !item.eligible} onClick={() => setConfirm('promote')}>
          <ShieldCheck size={15}/> Promote
        </button>)}
    </div>}
    {result && <p role="status">{result}</p>}
    {confirm && !active && <div className="cx-stack" role="group" aria-label="Confirm model change">
      <p>Replace <strong>{workspace.active}</strong> with <strong>{item.id}</strong> for future inspections? Earlier results retain their original model and threshold.</p>
      <div className="cx-actions">
        <button className="btn primary small" disabled={busy} onClick={() => run(confirm)}>
          {confirm === 'promote' ? 'Approve promotion' : 'Confirm rollback'}
        </button>
        <button className="btn small" onClick={() => setConfirm(null)}>Cancel</button>
      </div>
    </div>}
  </Card>
}

export default function Models(props: PageProps) {
  const { state, go } = props
  const { workspace, monitoring } = state
  const selected = new URLSearchParams(location.search).get('id')
  const first = state.models.find(item => item.id === selected)
  const ordered = first ? [first, ...state.models.filter(item => item !== first)] : state.models
  return <>
    <div className="cx-row">
      <div><h3>Station assignment</h3><p>{workspace.station} · Simulated deployment</p></div>
      <div className="cx-actions">
        <button className="btn" onClick={() => go('/app/evaluation')}><ArrowLeftRight size={15}/> Compare models</button>
        <button className="btn primary" onClick={() => go('/app/training')}>New experiment <ArrowRight size={15}/></button>
      </div>
    </div>
    <Readings items={[
      ['Active', workspace.active], ['Previous', workspace.previous ?? '—'], ['Shadow', workspace.shadow ?? 'Off'],
      ['Shadow disagreements', monitoring.shadow.n ? monitoring.shadow.disagreements + ' / ' + monitoring.shadow.n : '—'],
    ]}/>
    <p>A shadow version scores the same inputs alongside the active model. Only the active prediction controls the stream decision. Disagreements include recorded shadow runs for the active model.</p>
    <details><summary>Promotion requirements</summary>
      <p>Require a verified artifact, {state.dataset.id} lineage and compatible preprocessing. Both F1 and recall must reach 80% on the complete validation split. An owner must approve the change.</p>
    </details>
    {workspace.role !== 'owner' && <p>Promotion and rollback require owner access. Engineers and owners can check validation policy and run a shadow comparison.</p>}
    <div className="cx-cols">
      {ordered.map(item => <RegisterEntry key={item.id + item.stage} item={item} props={props}/>)}
    </div>
  </>
}
