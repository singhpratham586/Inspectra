import { useRef, useState } from 'react'
import { ArrowRight, Ban, CirclePlay, FolderUp, RotateCw } from 'lucide-react'
import type { Job, PageProps } from '../types'
import { Card, Empty, Readings, Tag, fixed, method, pct, stamp } from './kit'
import { trainingHost } from './execution'

const inflight = (job: Job) => job.status === 'running' || job.status === 'queued'

function Task({ job, props, canEdit }: { job: Job, props: PageProps, canEdit: boolean }) {
  const { busy, act, go } = props
  const mayRetry = job.status === 'failed' && job.attempts < 2
  const result = job.status === 'completed' && props.state.models.find(m => m.id === job.model)
  const source = props.state.datasets.find(d => d.id === job.dataset_id)
  return <Card title={method(job.method)} right={<Tag value={job.status}/>}>
    {source && <div className="cx-row"><strong>{source.name}</strong><Tag value="private">Private dataset</Tag></div>}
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
    {result && <>
      <div className="cx-row">
        <h3>Validation · {result.validation.n} images</h3>
        <Tag value={result.stage}/>
      </div>
      {result.calibration === 'normal' ? <>
        <Readings items={[
          ['False alarms', result.validation.fp + ' / ' + result.validation.n],
          ['False positive rate', pct(result.validation.fpr)],
          ['Cutoff', fixed(result.threshold, 4)],
        ]}/>
        <p>The cutoff uses the 95th percentile of held-out normal scores plus 0.03. Measuring recall and F1 requires labelled defects.</p>
      </> : <Readings items={[
        ['F1 score', pct(result.validation.f1)],
        ['Recall', pct(result.validation.recall)],
        ['Cutoff', fixed(result.threshold, 4)],
      ]}/>}
      <div className="cx-list">
        <div className="cx-row"><span>Training images</span><code>{result.train_count} · {source ? 'uploaded normals' : result.references.length + ' approved'}</code></div>
        <div className="cx-row"><span>Fit time</span><code>{fixed(result.fit_seconds, 2)} s</code></div>
        <div className="cx-row"><span>Fit and validation</span><code>{fixed(result.elapsed_seconds, 2)} s</code></div>
        {result.losses.length > 0 && <div className="cx-row">
          <span>Training MSE</span>
          <code>{fixed(result.losses[0], 7)} → {fixed(result.losses.at(-1), 7)}</code>
        </div>}
      </div>
      {result.custom ? <p>Check a validation image or upload a new part with the same framing. This model is private to your workspace.</p> :
        result.stage === 'candidate' && <p>Try this candidate on a sample. The station still uses <strong>{props.state.workspace.active}</strong>.</p>}
    </>}
    {inflight(job) && <p role="status">{job.logs.at(-1) ?? 'Waiting to start…'}</p>}
    {job.logs.length > 0 && <details>
      <summary>Run log · {job.logs.length} entries</summary>
      <pre>{job.logs.join('\n')}</pre>
    </details>}
    <div className="cx-row">
      <small className="cx-dim">Attempts {job.attempts} / 2</small>
      {result && <div className="cx-actions">
        <button className="btn small" onClick={() => go('/app/models?id=' + encodeURIComponent(job.model))}>View registry <ArrowRight size={14}/></button>
        {props.state.workspace.role !== 'viewer' && <button className="btn primary small"
          onClick={() => go('/app/inspect?model=' + encodeURIComponent(job.model))}>
          Inspect with model <ArrowRight size={14}/>
        </button>}
      </div>}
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
  const frozen = state.datasets.filter(d => d.frozen)
  const [source, setSource] = useState(() => new URLSearchParams(location.search).get('dataset') ?? frozen[0]?.id ?? '')
  const custom = frozen.find(d => d.id === source)
  const refs = state.references?.length ?? 0
  const trainCount = custom ? custom.items.filter(i => i.split === 'train').length : dataset.counts.train + refs
  const validationCount = custom ? custom.items.length - trainCount : dataset.counts.validation
  const defects = custom?.items.filter(i => i.label === 'defect').length
  const pending = useRef<Record<string, string>>({})
  const host = trainingHost(workspace)
  const canEdit = host.enabled && ['owner','engineer'].includes(workspace.role)
  const reason = !host.enabled ? 'Training is disabled on this host. Run the local training workflow from the repository.' :
    !canEdit ? 'Training requires engineer or owner access.' :
    source && !custom ? 'This dataset is unavailable. Choose a frozen dataset or upload a new one.' :
    jobs.some(inflight) ? 'Wait for the current job to finish or cancel it before starting another.' :
    jobs.length >= 4 ? 'This workspace has used all four experiment slots.' : ''
  async function launch() {
    // Keep the same id on network failure so a retry cannot create a second job.
    const key = source + '/' + recipe
    const request_id = pending.current[key] ??= crypto.getRandomValues(new Uint32Array(4)).join('-')
    if (await act('/train', { method:recipe, dataset_id:custom?.id, request_id })) delete pending.current[key]
  }
  return <>
    <Readings items={[
      ['Training normals', trainCount],
      ['Validation images', validationCount],
      ['Completed', jobs.filter(job => job.status === 'completed').length],
      ['Slots used', jobs.length + ' / 4'],
    ]}/>
    <div className="cx-cols">
      <Card title="New experiment" right={<Tag value={host.enabled ? 'info' : 'blocked'}>{host.label}</Tag>}>
        <div className="cx-row">
          <label className="cx-field">Training dataset
            <select value={source} onChange={e => setSource(e.target.value)}>
              {source && !custom && <option disabled value={source}>Dataset unavailable</option>}
              <option value="">{dataset.name} · Synthetic</option>
              {frozen.map(d => <option key={d.id} value={d.id}>{d.name} · {d.items.length} images</option>)}
            </select>
          </label>
          {canEdit && <button className="btn small" onClick={() => go('/app/datasets?import=1')}>
            <FolderUp size={15}/> Upload dataset
          </button>}
        </div>
        {custom ? <p>Only your uploaded normals train this model. Validation uses {validationCount - (defects ?? 0)} separate normal images
          {defects ? ' and ' + defects + (defects === 1 ? ' labelled defect.' : ' labelled defects.') : '. With no labelled defects, the model estimates its cutoff from normal scores.'}</p>
          : !source && <p>Use the built-in parts or upload a folder with at least eight normal images of your own product.</p>}
        <label className="cx-field">Method
          <select value={recipe} onChange={e => setRecipe(e.target.value)}>
            <option value="patch">Patch memory</option>
            <option value="recon">Reconstruction</option>
          </select>
        </label>
        {recipe === 'patch' ?
          <p>Fit a memory bank from normal patches. Choose Reconstruction to train a decoder and track loss over 18 epochs.</p> :
          <p>Train a linear decoder with mini-batch gradient descent. Large reconstruction errors help locate unusual surface features.</p>}
        <div className="cx-list">
          <div className="cx-row"><span>{custom?.name ?? dataset.id}</span><code>{custom ? trainCount + ' normals' : dataset.counts.train + ' normal + ' + refs + ' approved'}</code></div>
          <div className="cx-row"><span>Preprocessing</span><code>128 × 128 · luma</code></div>
          {host.enabled && <div className="cx-row"><span>Time limit</span><code>{host.limit} s per attempt</code></div>}
          {recipe === 'patch' ?
            <div className="cx-row"><span>Memory bank</span><code>{Math.min(24, trainCount)} references</code></div> :
            <div className="cx-row"><span>SGD</span><code>18 epochs · batch 8 · LR 0.035</code></div>}
        </div>
        <p>Run one experiment at a time, up to four per workspace. {custom ? 'Private models are available for image inspection in this workspace.' : 'Each successful run registers a candidate. The test set stays locked.'}</p>
        {host.shared && <p>Shared capacity allows two simultaneous runs and 32 starts per rolling 24 hours across the site. If capacity is full, retry later. Progress and results survive refresh.</p>}
        {reason && <p className="cx-warn">{reason}</p>}
        <div className="cx-actions">
          <button className="btn primary" disabled={busy || !!reason} onClick={launch}>
            <CirclePlay size={16}/> {recipe === 'patch' ? 'Start fitting' : 'Start training'}
          </button>
          <button className="btn" onClick={() => go(custom ? '/app/datasets?import=1&dataset=' + custom.id : '/app/datasets')}>View dataset</button>
        </div>
      </Card>
      <div className="cx-stack">
        {jobs.length ? jobs.map(job => <Task key={job.id} job={job} props={props} canEdit={canEdit}/>) :
          <Card title="Run history"><Empty>{canEdit
            ? 'Choose a method and start a run. Progress, validation scores and a link to try the model will appear here.'
            : 'No experiments recorded in this workspace.'}</Empty></Card>}
      </div>
    </div>
  </>
}
