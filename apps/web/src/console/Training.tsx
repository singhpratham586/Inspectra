import { useRef, useState } from 'react'
import { ArrowRight, Ban, CirclePlay, RotateCw } from 'lucide-react'
import type { Job, PageProps } from '../types'
import { Card, Empty, Readings, Tag, method, stamp } from './kit'

const inflight = (job: Job) => job.status === 'running' || job.status === 'queued'

function Task({ job, props, canEdit }: { job: Job, props: PageProps, canEdit: boolean }) {
  const { busy, act, go } = props
  const mayRetry = job.status === 'failed' && job.attempts < 2
  return <Card title={method(job.method)} right={<Tag value={job.status}/>}>
    <div className="cx-row">
      <code>{job.id}</code>
      <time dateTime={job.ts} className="cx-dim">{stamp(job.ts)}</time>
    </div>
    <div>
      <div className="cx-row">
        <span>{job.model || 'Awaiting registration'}</span>
        <code>{Math.round(job.progress)}%</code>
      </div>
      <progress max={100} value={job.progress} aria-label="Experiment progress"/>
    </div>
    {job.error && <p className="cx-bad" role="alert">{job.error}</p>}
    {job.logs.length > 0 && <details open={inflight(job)}>
      <summary>Run log · {job.logs.length} entries</summary>
      <pre>{job.logs.join('\n')}</pre>
    </details>}
    <div className="cx-row">
      <small className="cx-dim">Attempts {job.attempts} / 2</small>
      {job.status === 'completed' &&
        <button className="btn small" onClick={() => go('/app/models')}>View registry <ArrowRight size={14}/></button>}
      {canEdit && (inflight(job) || mayRetry) && <button className="btn small"
        disabled={busy || (mayRetry && props.state.jobs.some(inflight))}
        onClick={() => act('/jobs', {id: job.id, action: mayRetry ? 'retry' : 'cancel'})}>
        {mayRetry ? <><RotateCw size={14}/> Retry</> : <><Ban size={14}/> Cancel</>}
      </button>}
    </div>
  </Card>
}

export default function Training(props: PageProps) {
  const { state, act, busy, go } = props
  const { jobs, workspace, dataset } = state
  const [recipe, setRecipe] = useState('patch')
  const refs = state.references?.length ?? 0
  const pending = useRef<Record<string, string>>({})
  const canEdit = workspace.training && ['owner','engineer'].includes(workspace.role)
  const reason = !workspace.training ? 'Training is disabled on this host. Run the local training workflow from the repository.' :
    !canEdit ? 'Training requires engineer or owner access.' :
    jobs.some(inflight) ? 'Wait for the current job to finish or cancel it before starting another.' :
    jobs.length >= 4 ? 'This workspace has used all four experiment slots.' : ''
  async function launch() {
    // Keep the same id on network failure so a retry cannot create a second job.
    const request_id = pending.current[recipe] ??= crypto.getRandomValues(new Uint32Array(4)).join('-')
    if (await act('/train', { method:recipe, request_id })) delete pending.current[recipe]
  }
  return <>
    <Readings items={[
      ['Normal parts', dataset.counts.train + refs],
      ['Validation images', dataset.counts.validation],
      ['Completed', jobs.filter(job => job.status === 'completed').length],
      ['Slots used', jobs.length + ' / 4'],
    ]}/>
    <div className="cx-cols">
      <Card title="New experiment" right={<code className="cx-dim">{dataset.id}</code>}>
        <label className="cx-field">Method
          <select value={recipe} onChange={e => setRecipe(e.target.value)}>
            <option value="patch">Patch memory</option>
            <option value="recon">Reconstruction</option>
          </select>
        </label>
        {recipe === 'patch' ?
          <p>Fit a memory bank of normal patch features. At inference, compare each patch with its nearest reference at the same position.</p> :
          <p>Train a linear decoder with mini-batch gradient descent. Large reconstruction errors help locate unusual surface features.</p>}
        <div className="cx-list">
          <div className="cx-row"><span>Source</span><code>{dataset.counts.train} normal + {refs} approved</code></div>
          <div className="cx-row"><span>Preprocessing</span><code>128 × 128 · luma</code></div>
          <div className="cx-row"><span>Worker</span><code>CPU · 180 s limit</code></div>
          {recipe === 'patch' ?
            <div className="cx-row"><span>Memory bank</span><code>24 references</code></div> :
            <div className="cx-row"><span>SGD</span><code>18 epochs · batch 8 · LR 0.035</code></div>}
        </div>
        <p>One job can run at a time. Completion registers a candidate. Reviews stay separate from training, and the test set stays locked.</p>
        {reason && <p className="cx-warn">{reason}</p>}
        <div className="cx-actions">
          <button className="btn primary" disabled={busy || !!reason} onClick={launch}>
            <CirclePlay size={16}/> {recipe === 'patch' ? 'Start fitting' : 'Start training'}
          </button>
          <button className="btn" onClick={() => go('/app/datasets')}>View dataset</button>
        </div>
      </Card>
      <div className="cx-stack">
        {jobs.length ? jobs.map(job => <Task key={job.id} job={job} props={props} canEdit={canEdit}/>) :
          <Card title="Run history"><Empty>Start an experiment to see worker progress, logs and its registered model.</Empty></Card>}
      </div>
    </div>
  </>
}
