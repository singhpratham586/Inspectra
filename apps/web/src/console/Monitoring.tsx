import { useState } from 'react'
import { ArrowRight, Pause, Play } from 'lucide-react'
import type { PageProps } from '../types'
import { Card, Readings, Tag, fixed, pct } from './kit'
import './monitoring.css'

function Distribution({ state, go }: PageProps) {
  const { model, scores, reference, drift } = state.monitoring
  const [bin, setBin] = useState<number | null>(null)
  const bucket = (score: number) => Math.min(9, Math.floor(score * 10))
  const matches = state.inspections.filter(i => i.model === model && i.stream).slice(0, drift.window)
    .filter(i => bucket(i.score) === bin)
  return <Card title="Anomaly score distribution" right={<Tag value={drift.status}>
    {drift.status === 'insufficient' ? 'Insufficient evidence' : drift.status === 'stable' ? 'Below alert limit' : 'Investigate shift'}
  </Tag>}>
    <div className="cx-actions">
      <small className="cx-info">▮ Stream · {scores.length}</small>
      <small className="cx-dim">▮ Validation · {reference.length}</small>
      <small className="cx-dim">Share of images per interval</small>
    </div>
    <div className="cx-hist" role="group" aria-label="Filter recent stream inspections by score">
      {Array.from({length:10}, (_, i) => {
        const live = scores.filter(s => bucket(s) === i).length
        const ref = reference.filter(s => bucket(s) === i).length
        const legend = `${i / 10} to ${(i+1) / 10} · Stream ${live} · Validation ${ref}`
        return <button key={i} title={legend} aria-label={legend} aria-pressed={bin === i} onClick={() => setBin(i === bin ? null : i)}>
          <span>
            <i style={{height: pct(live / (scores.length || 1))}}/>
            <i style={{height: pct(ref / (reference.length || 1))}}/>
          </span>
          <code>{(i / 10).toFixed(1)}</code>
        </button>
      })}
    </div>
    {bin !== null ? <div className="cx-list">
      <div className="cx-row">
        <h3>Scores {bin/10}–{(bin+1)/10} · {matches.length} stream results</h3>
        <button className="btn small" onClick={() => setBin(null)}>Clear filter</button>
      </div>
      {matches.map(i => <div className="cx-row" key={i.id}>
        <code>{i.sample} · {fixed(i.score)}</code>
        <Tag value={i.decision}/>
        <button className="btn small" onClick={() => go('/app/inspect?id=' + i.id)}>
          {i.id.slice(-8)} <ArrowRight size={13}/>
        </button>
      </div>)}
    </div> : <p>Choose an interval to inspect matching frames. Each label marks the lower edge of a 0.1-wide bin.</p>}
    <div className="cx-row">
      <code>KS distance · {scores.length ? fixed(drift.distance) : '—'}</code>
      <code>Alert above · {drift.status === 'insufficient' ? '—' : fixed(drift.threshold)}</code>
    </div>
    <p>Two-sample Kolmogorov–Smirnov screening compares up to {drift.window} recent stream scores with the active model’s validation scores. At least {drift.minimum} observations per group are required.</p>
    {drift.status === 'alert' && <p className="cx-warn">The score distribution has changed. Compare lighting, surface mix and reference images before considering a new fit.</p>}
    <details>
      <summary>How the alert works</summary>
      <p>The maximum gap between empirical cumulative distributions must exceed 1.36 × √(1/n + 1/m). Repeated simulated frames are correlated, so this is a screening rule only.</p>
    </details>
  </Card>
}

function Scenario({ state, go, act, busy }: PageProps) {
  const { stream, workspace, monitoring } = state
  const { shift } = monitoring
  const playing = stream.status === 'playing'
  return <Card title="Acquisition shift" right={<Tag value={stream.status}>{playing ? 'Playing' : 'Paused'}</Tag>}>
    <p>Collect a reference run, then dim the simulated camera light. A vibration signal changes alongside it. Every frame runs through the registered model.</p>
    <div className="cx-table">
      <table>
        <thead><tr><th>Condition</th><th>Frames</th><th>Mean score</th></tr></thead>
        <tbody>
          <tr><td>Standard</td><td>{shift.normal_n}</td><td>{shift.normal_n ? fixed(shift.normal_mean) : '—'}</td></tr>
          <tr><td>Dim light</td><td>{shift.n}</td><td>{shift.n ? fixed(shift.mean) : '—'}</td></tr>
        </tbody>
      </table>
    </div>
    <p>All retained stream results for {monitoring.model}. Camera mode · <strong>{stream.shift ? 'Dim light' : 'Standard'}</strong></p>
    {workspace.role !== 'viewer' ? <div className="cx-actions">
      {[false, true].map(value => <button key={String(value)} className="btn small" disabled={busy || (playing && value === stream.shift)}
        onClick={() => act('/stream',{action:'play',shift:value,speed:4})}>
        <Play size={14}/>{value ? 'Dim light' : 'Standard'} 4×
      </button>)}
      <button className="btn small" disabled={busy || !playing} onClick={() => act('/stream',{action:'pause'})}>
        <Pause size={14}/> Pause
      </button>
    </div> : <p>Stream controls require reviewer access or higher.</p>}
    <button className="btn" onClick={() => go('/app/investigate')}>Investigate evidence <ArrowRight size={14}/></button>
  </Card>
}

export default function Monitoring(props: PageProps) {
  const { monitoring:m, inspections } = props.state
  const examples = inspections.filter(i => i.model === m.model && i.quality.length)
  return <>
    <div className="cx-row">
      <h3>Active model · {m.model}</h3>
      <p>Retained inspections · {props.state.workspace.station}</p>
    </div>
    <Readings items={[
      ['Inspections', m.n], ['p50 latency', m.n ? fixed(m.p50, 1) + ' ms' : '—'],
      ['p95 latency', m.n ? fixed(m.p95, 1) + ' ms' : '—'],
      ['Parts / min', m.n > 1 ? fixed(m.throughput, 1) : '—'],
      ['Quality flags', m.quality], ['Errors', m.errors],
    ]}/>
    <div className="cx-split">
      <Distribution {...props}/>
      <div className="cx-stack">
        <Scenario {...props}/>
        <Card title="Image quality" right={<code>{m.quality} / {m.n}</code>}>
          {examples.length ? <>
            <p>Latest quality flags. Check exposure and focus before interpreting surface scores.</p>
            <div className="cx-list">{examples.slice(0,4).map(i =>
              <div className="cx-row" key={i.id}>
                <Tag value="review">{i.quality.join(' · ')}</Tag>
                <button className="btn small" onClick={() => props.go('/app/review?id=' + i.id)}>
                  {i.id.slice(-8)} <ArrowRight size={14}/>
                </button>
              </div>)}</div>
          </> : <p>No quality issues recorded for this version.</p>}
        </Card>
      </div>
    </div>
  </>
}
