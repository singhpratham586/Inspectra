import { useState } from 'react'
import { ArrowUpRight, ListFilter } from 'lucide-react'
import type { PageProps } from '../types'
import { Card, Empty, human, stamp } from './kit'
import './activity.css'

export default function Activity({ state, go }: PageProps) {
  const [query, setQuery] = useState('')
  const [model, setModel] = useState('')
  const [type, setType] = useState('')
  const [limit, setLimit] = useState(24)
  const filtered = state.events.filter(row =>
    (!model || row.model === model) &&
    (!type || row.type === type) &&
    [row.id,row.detail,row.type,row.model,row.inspection].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  const types = [...new Set(state.events.map(e => e.type))].sort()
  function clear() { setModel(''); setType(''); setQuery(''); setLimit(24) }
  return <Card title="Audit history" right={<code>{filtered.length} of {state.events.length} recent events</code>}>
    <div className="cx-actions">
      <label className="cx-field">Search history
        <input type="search" placeholder="Inspection ID, job or keyword" value={query} onChange={e => setQuery(e.target.value)}/>
      </label>
      <label className="cx-field">Model
        <select value={model} onChange={e => setModel(e.target.value)}>
          <option value="">All versions</option>
          {state.models.map(m => <option key={m.id}>{m.id}</option>)}
        </select>
      </label>
      <label className="cx-field">Event
        <select value={type} onChange={e => setType(e.target.value)}>
          <option value="">All events</option>
          {types.map(t => <option key={t} value={t}>{human(t)}</option>)}
        </select>
      </label>
    </div>
    <div className="cx-row">
      <p>Newest first · Up to 250 events · Local time</p>
      <button className="btn small" disabled={!query && !model && !type} onClick={clear}><ListFilter size={14}/> Clear filters</button>
    </div>
    {filtered.length ? <div className="cx-timeline">
      {filtered.slice(0,limit).map(row => <details key={row.id}>
        <summary>
          <div className="cx-row">
            <div className="cx-actions">
              <span className="cx-info">{human(row.type)}</span>
              {row.model && <code>{row.model}</code>}
            </div>
            <time dateTime={row.ts}>{stamp(row.ts)}</time>
          </div>
          <p>{row.detail}</p>
        </summary>
        <div className="cx-row">
          <code>Event #{row.id} · {row.ts}</code>
          {row.inspection && (state.inspections.some(i => i.id === row.inspection) ?
          <button className="btn small" onClick={() => go('/app/inspect?id=' + row.inspection)}>
            {row.inspection} <ArrowUpRight size={14}/>
          </button> : <code>{row.inspection} · No saved result in recent history</code>)}
        </div>
      </details>)}
    </div> : <Empty>No matching activity. Try another filter.</Empty>}
    {filtered.length > limit && <button className="btn" onClick={() => setLimit(limit + 24)}>Load earlier events</button>}
  </Card>
}
