import { useState } from 'react'
import { ArrowRight, Search } from 'lucide-react'
import type { PageProps } from '../types'
import { Card, Empty, Tag, fixed, stamp } from './kit'
import './monitoring.css'

export default function Investigation({ state, go }: PageProps) {
  const { signals, hypotheses, procedures } = state.investigation
  const [active, setActive] = useState('')
  const [query, setQuery] = useState('')
  const [condition, setCondition] = useState('all')
  const source = hypotheses.find(h => h.procedure === active)
  const rows = signals.filter(s => (!source || source.inspections.includes(s.inspection))
    && (condition === 'all' || s.shift === (condition === 'shift')))
  const docs = procedures.filter(p => [p.id,p.title,p.text].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  const images = new Map(state.inspections.map(item => [item.id, item]))
  return <>
    <div className="cx-row">
      <p>Simulated sensors · Deterministic retrieval · No external AI</p>
      <button className="btn" onClick={() => go('/app/monitoring')}>Run a shift scenario <ArrowRight size={15}/></button>
    </div>
    <div className="cx-split">
      <Card title="Hypotheses for human review" right={<code>{signals.length} aligned {signals.length === 1 ? 'frame' : 'frames'}</code>}>
        {hypotheses.length ? <>
          <p>Ranked by matching frame count across up to 50 recent stream captures. Concurrent changes suggest checks and cannot establish a machine fault.</p>
          <div className="cx-list">
            {hypotheses.map((item,i) => <div key={item.procedure} className="cx-stack">
              <div className="cx-row">
                <h3><span className="cx-info">{String(i + 1).padStart(2,'0')}</span>　{item.title}</h3>
                <code className="cx-dim">{item.procedure}</code>
              </div>
              <div>
                <p><strong>Evidence</strong> · {item.evidence}</p>
                <p><strong>Missing</strong> · {item.missing}</p>
                <p><strong>Next check</strong> · {item.check}</p>
              </div>
              <div className="cx-actions">
                <button className="btn small" aria-pressed={active === item.procedure} onClick={() => {
                  setActive(active === item.procedure ? '' : item.procedure)
                  setCondition('all')
                }}>
                  {active === item.procedure ? 'Clear evidence filter' : 'Filter to ' + item.inspections.length + (item.inspections.length === 1 ? ' frame' : ' frames')}
                </button>
                <button className="btn small" onClick={() => setQuery(item.procedure)}>
                  <Search size={13}/> Find procedure
                </button>
              </div>
            </div>)}
          </div>
        </> : <Empty>{signals.length ? 'No rule matched recent frames.' : 'Run the stream to align model results with simulated light and vibration readings.'}</Empty>}
      </Card>
      <div className="cx-stack">
        <Card title="Procedure library" right={<span className="cx-tagline">Read only</span>}>
          <input type="search" aria-label="Search procedures" placeholder="Search by ID or keyword" value={query}
            onChange={e => setQuery(e.target.value)}/>
          <div className="cx-list">{docs.map(doc => <div key={doc.id}>
            <code className="cx-info">{doc.id}</code><h3>{doc.title}</h3><p>{doc.text}</p>
          </div>)}</div>
          {!docs.length && <p>No matching procedures.</p>}
          {query && <button className="btn small" onClick={() => setQuery('')}>Show all procedures</button>}
        </Card>
        <Card title="Signal baseline">
          <p>Each simulated sensor reading precedes its paired frame by at most 250 ms. The largest absolute z-score measures deviation from the reference conditions.</p>
          <div className="cx-row"><span>Illumination</span><code>800 ± 35 lx</code></div>
          <div className="cx-row"><span>Vibration</span><code>2 ± 0.25 mm/s</code></div>
          <p>± denotes one standard deviation. A deviation above three triggers a procedure match.</p>
        </Card>
      </div>
    </div>
    <Card title={source ? source.title + ' · evidence' : 'Frame evidence'} right={
      <select value={condition} aria-label="Filter acquisition conditions" onChange={e => setCondition(e.target.value)}>
        <option value="all">All conditions</option>
        <option value="reference">Standard</option>
        <option value="shift">Dim light</option>
      </select>
    }>
      {source && <div className="cx-row"><code>{source.procedure}</code>
        <button className="btn small" onClick={() => setActive('')}>Remove hypothesis filter</button>
      </div>}
      {rows.length ? <div className="cx-table cx-evidence" tabIndex={0}>
        <table>
          <thead><tr><th>Part</th><th>Sensor time</th><th>Decision</th><th>Light</th>
            <th>Vibration</th><th>Max |z|</th><th>Inspection</th></tr></thead>
          <tbody>{rows.map(row => {
            const item = images.get(row.inspection)
            return <tr key={row.inspection}>
              <td><span className="cx-actions">{item && <img className="cx-signal" src={item.image} alt={item.sample} loading="lazy"/>}
                {row.shift ? 'Dim light' : 'Standard'}</span></td>
              <td><time dateTime={row.ts}>{stamp(row.ts)}</time></td>
              <td><Tag value={row.decision}/></td>
              <td>{row.lux} lx</td><td>{fixed(row.vibration,2)} mm/s</td>
              <td className={row.z > 3 ? 'cx-warn' : ''}>{fixed(row.z,2)}</td>
              <td><button className="btn small" onClick={() => go('/app/review?id=' + row.inspection)}>
                {row.inspection.slice(-8)} <ArrowRight size={13}/>
              </button></td>
            </tr>
          })}</tbody>
        </table>
      </div> : <p>No matching sensor frames.</p>}
    </Card>
  </>
}
