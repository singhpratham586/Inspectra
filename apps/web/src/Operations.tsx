import { useEffect, useState, useRef } from 'react'
import {
  Activity,
  ArrowRight,
  ChevronRight,
  ClipboardCheck,
  FileUp,
  FlaskConical,
  Pause,
  Play,
  RotateCcw,
  ScanLine,
  SkipForward,
} from 'lucide-react'
import { Badge } from './main'
import Lab from './Lab'
import type { Inspection, Audit, PageProps } from './types'

type Ops = PageProps & { stage?: Audit; pending: number }
const time = (ts: string) => new Date(ts).toLocaleTimeString([], { hour12: false })
const titles = ['All', 'Pass', 'Review', 'Fail'] as const
function Analytics({ items, go }: { items: Inspection[]; go: Ops['go'] }) {
  const [filter, select] = useState('All')
  const visible = items.filter((i) => filter === 'All' || i.decision === filter.toLowerCase())
  const points = visible.slice(0, 36).reverse()
  return (
    <>
      <div className="counts">
        {titles.map((k) => (
          <button
            className={'panel ' + k.toLowerCase()}
            key={k}
            aria-pressed={filter === k}
            onClick={() => select(k)}
          >
            <span>{k === 'All' ? 'Inspections' : k}</span>
            <b>{k === 'All' ? items.length : items.filter((i) => i.decision === k.toLowerCase()).length}</b>
          </button>
        ))}
      </div>
      <section className="panel trend">
        <div className="row wrap between">
          <h3>Anomaly score</h3>
          <span className="muted">
            Latest {points.length} · time ordered · {filter}
          </span>
        </div>
        {points.length ? (
          <>
            <div className="bars">
              {points.map((i) => (
                <button
                  key={i.id}
                  onClick={() => go('/app/inspect?id=' + i.id)}
                  title={time(i.ts) + ' · ' + i.decision + ' · ' + i.score.toFixed(3)}
                  className={i.decision}
                  style={{ height: Math.max(2, i.score * 100) + '%' }}
                />
              ))}
            </div>
            <div className="row between muted mono">
              <span>{time(points[0].ts)}</span>
              <span>0 – 1</span>
              <span>{time(points.at(-1)!.ts)}</span>
            </div>
          </>
        ) : (
          <p className="muted">No {filter === 'All' ? '' : filter.toLowerCase()} inspections yet.</p>
        )}
      </section>
      <section className="panel recents">
        <h3>Recent results</h3>
        {visible.slice(0, 10).map((i) => (
          <button className="result-line" key={i.id} onClick={() => go('/app/inspect?id=' + i.id)}>
            <img loading="lazy" src={i.image} alt="" />
            <div>
              <strong>{i.sample}</strong>
              <small className="muted">{time(i.ts)}</small>
            </div>
            <code>{i.model}</code>
            <code>{i.score.toFixed(3)}</code>
            <span className="muted">{i.latency.toFixed(1)} ms</span>
            <Badge value={i.decision} />
            <ChevronRight size={15} />
          </button>
        ))}
        {!visible.length && <p className="muted">Results will appear here after inference.</p>}
      </section>
    </>
  )
}
function Reading({ i, go }: { i: Inspection; go: Ops['go'] }) {
  return (
    <section className="panel reading stack">
      <div className="row between">
        <h3>Inspection result</h3>
        <Badge value={i.decision} />
      </div>
      <div>
        <div className="muted">Anomaly score</div>
        <b className="read-score mono">{i.score.toFixed(3)}</b>
        <div className={'score ' + i.decision}>
          <div style={{ width: i.score * 100 + '%' }} />
          <i style={{ left: i.threshold * 100 + '%' }} />
        </div>
        <div className="row between">
          <small>Threshold</small>
          <code>{i.threshold.toFixed(3)}</code>
        </div>
      </div>
      <dl>
        {[
          ['Specimen', i.sample],
          ['Model', i.model],
          ['Inference', i.latency.toFixed(2) + ' ms'],
          ['Quality', i.quality.join(', ') || 'Within limits'],
          ['Captured', time(i.ts)],
        ].map(([k, v]) => (
          <div className="row between" key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {i.shift && <span className="review">Simulated acquisition shift</span>}
      {i.shadow && (
        <div className="muted">
          Shadow · {i.shadow.model} · {i.shadow.score.toFixed(3)} · {i.shadow.decision}
        </div>
      )}
      <code className="muted">{i.id}</code>
      <button className="btn" onClick={() => go('/app/review?id=' + i.id)}>
        <ClipboardCheck size={16} />
        Review this result
      </button>
    </section>
  )
}
function Inspect({ state, model, go, act, busy }: Ops) {
  const params = new URLSearchParams(location.search),
    id = params.get('id')
  const item = state.inspections.find((i) => i.id === id && i.model === model.id)
  const heldOut =
    state.datasets.find((d) => d.id === model.dataset)?.items.filter((i) => i.split === 'validation') ?? []
  const previous = params.get('sample') || item?.sample
  const [choice, pick] = useState(previous)
  const key =
    choice === 'upload'
      ? choice
      : model.custom
        ? ((heldOut.find((i) => i.id === choice) ?? heldOut[0])?.id ?? 'upload')
        : choice && state.samples.some((s) => s.id === choice)
          ? choice
          : 'scratch'
  const [file, upload] = useState<File>()
  const [source, set] = useState('')
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (file) {
      const src = URL.createObjectURL(file)
      set(src)
      return () => URL.revokeObjectURL(src)
    }
    set('')
  }, [file])
  const samples = model.custom ? heldOut : state.samples.filter((s) => s.split === 'demo' || s.id === key)
  async function run() {
    const form = new FormData()
    if (file) {
      form.append('file', file)
      form.append('model', model.id)
    }
    const res = await act(file ? '/upload' : '/inspect', file ? form : { sample: key, model: model.id })
    if (res) go('/app/inspect?id=' + res.id)
  }
  const [changed, mark] = useState(false)
  const show = item && !changed
  const src = source || samples.find((s) => s.id === key)?.image
  return (
    <div className="stack">
      <section className="panel row wrap actions">
        <select
          aria-label="Specimen"
          className="fill"
          value={file ? 'upload' : key}
          onChange={(e) => {
            pick(e.target.value)
            mark(true)
            upload(undefined)
          }}
        >
          {(file || key === 'upload') && (
            <option value="upload" disabled>
              {file?.name || 'Uploaded frame'}
            </option>
          )}
          {samples.map((s, index) => (
            <option key={s.id} value={s.id}>
              {model.custom ? 'Validation ' + (index + 1) + ' · ' + s.label : 'Sample · ' + s.id}
            </option>
          ))}
        </select>
        <input
          type="file"
          hidden
          ref={input}
          accept="image/png,image/jpeg,image/webp"
          onChange={(e) => {
            if (e.target.files?.[0]) {
              upload(e.target.files[0])
              mark(true)
            }
            e.target.value = ''
          }}
        />
        <button className="btn" onClick={() => input.current?.click()}>
          <FileUp size={16} />
          Upload image
        </button>
        <button
          className="btn primary"
          disabled={busy || (!file && key === 'upload') || state.workspace.role === 'viewer'}
          onClick={run}
        >
          <ScanLine size={17} />
          {busy ? 'Inspecting…' : 'Run inspection'}
        </button>
      </section>
      <div className="pair">
        {show ? (
          <>
            <Lab item={item} />
            <Reading i={item} go={go} />
          </>
        ) : (
          <>
            <section className="panel blank">
              {src && <img src={src} alt="Chosen specimen" />}
              <p>
                {file?.name || (model.custom && key !== 'upload' ? 'Held-out image · ' + key.slice(-6) : key)}
              </p>
            </section>
            <section className="panel reading stack">
              <h3>
                {id && !state.inspections.some((i) => i.id === id)
                  ? 'Result no longer available'
                  : 'Ready to inspect'}
              </h3>
              {model.custom ? (
                <p>
                  <strong>{model.dataset_name}</strong> · Try a held-out image or upload a new photo of the
                  same product. Match the training angle, lighting and framing. The model compares grayscale
                  images.
                </p>
              ) : (
                <p>
                  Use a centered, top-down steel flange with eight bolt holes on a dark background. Other
                  parts fall outside this model’s scope.
                </p>
              )}
              <p className="muted">
                PNG, JPEG or WebP · 64–4096 px per side · up to 8 MP. Use files under 4 MB for the hosted
                demo.
              </p>
              <div className="row between">
                <span>Threshold</span>
                <code>{model.threshold.toFixed(3)}</code>
              </div>
              <p className="muted">
                The score measures deviation from normal samples. It is not a probability.
              </p>
            </section>
          </>
        )}
      </div>
      {state.workspace.role === 'viewer' && (
        <p className="review">Reviewer access is required to run inspections.</p>
      )}
      {key === 'upload' && !file && <p className="muted">Select the file again to rerun a private upload.</p>}
    </div>
  )
}
const steps = ['acquire', 'preprocess', 'inference', 'localise', 'inspection']
function Live(props: Ops) {
  const { state, act, busy, go, stage } = props,
    s = state.stream,
    playing = s.status === 'playing'
  const items = state.inspections.filter((i) => i.stream === s.id),
    last = items[0]
  const send = (action: string, value = {}) => act('/stream', { action, ...value })
  const locked = state.workspace.role === 'viewer' || busy
  const [step, highlight] = useState(4)
  useEffect(() => {
    if (!stage || !playing) return
    const n = steps.indexOf(stage.type)
    if (n >= 0) highlight(n)
  }, [playing, stage])
  const error = state.events.find((e) => ['error', 'inspection', 'stream'].includes(e.type))
  return (
    <div className="stack">
      <section className="panel control stack">
        <div className="row wrap between">
          <div className="row">
            <i className={'light ' + (playing ? 'pass' : 'review')} />
            <strong>{playing ? 'Playing' : 'Paused'}</strong>
            <span className="muted">Simulated line · real inference</span>
          </div>
          <code>{s.index} / 120 frames</code>
        </div>
        <div className="row wrap">
          <button className="btn primary" disabled={locked} onClick={() => send(playing ? 'pause' : 'play')}>
            {playing ? <Pause size={16} /> : <Play size={16} />}
            {playing ? 'Pause' : 'Play'}
          </button>
          <button className="btn" disabled={locked || playing} onClick={() => send('step')}>
            <SkipForward size={15} />
            Step
          </button>
          <button className="btn" disabled={locked} onClick={() => send('restart')}>
            <RotateCcw size={15} />
            Restart
          </button>
          <select
            aria-label="Playback speed"
            disabled={locked}
            value={s.speed}
            onChange={(e) => send('configure', { speed: Number(e.target.value) })}
          >
            {[0.5, 1, 2, 4].map((x) => (
              <option value={x} key={x}>
                {x}×
              </option>
            ))}
          </select>
          <label className="row">
            <input
              type="checkbox"
              checked={s.shift}
              disabled={locked}
              onChange={(e) => send('configure', { shift: e.target.checked })}
            />
            Simulate lighting shift
          </label>
        </div>
        {error?.type === 'error' && <p className="error">{error.detail}</p>}
      </section>
      {state.workspace.role === 'viewer' && (
        <p className="review">Reviewer access is required to control the line.</p>
      )}
      <div className="pipeline">
        {steps.map((k, i) => (
          <div key={i} className={playing && i === step ? 'on' : ''}>
            {['Capture', 'Prepare', 'Infer', 'Localize', 'Record'][i]}
          </div>
        ))}
      </div>
      {last ? (
        <div className="pair">
          <Lab key={last.id} item={last} compact />
          <Reading i={last} go={go} />
        </div>
      ) : (
        <div className="panel blank">
          <ScanLine size={46} />
          <h2>{playing ? 'Waiting for the first result' : 'Station ready'}</h2>
          <p>Each frame runs through {state.workspace.active}. Press Play or Step to inspect a part.</p>
        </div>
      )}
      <div className="row between wrap muted">
        <code>{s.id}</code>
        <span>
          Workspace review backlog · {props.pending} &nbsp; / &nbsp; Queued fits ·{' '}
          {state.jobs.filter((j) => j.status === 'queued').length}
        </span>
      </div>
      <Analytics items={items} go={go} />
    </div>
  )
}
export default function Operations(props: Ops) {
  const { page, state, pending, go } = props
  if (page === 'live') return <Live {...props} />
  if (page === 'inspect') return <Inspect {...props} />
  return (
    <div className="stack">
      <div className="entrances">
        {(
          [
            [
              'live',
              Activity,
              'Live inspection',
              state.stream.status === 'playing' ? 'Simulation running' : 'Start a simulated batch',
            ],
            ['inspect', ScanLine, 'Inspect a specimen', 'Try a known surface scratch'],
            ['review', ClipboardCheck, 'Review queue', pending + ' awaiting judgement'],
            ['training', FlaskConical, 'Experiments', state.jobs.length + ' registered jobs'],
          ] as const
        ).map(([path, Icon, name, detail]) => (
          <button className="panel" key={path} onClick={() => go('/app/' + path)}>
            <Icon size={21} />
            <strong>{name}</strong>
            <span>{detail}</span>
            <ArrowRight size={17} />
          </button>
        ))}
      </div>
      <div className="row wrap between">
        <h2>Station activity</h2>
        <span className="muted">Last 500 results · all models</span>
      </div>
      <Analytics items={state.inspections} go={go} />
    </div>
  )
}
