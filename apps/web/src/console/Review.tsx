import { useEffect, useState } from 'react'
import { ArrowRight, CircleCheck, ScanLine } from 'lucide-react'
import type { Decision, Inspection, PageProps, Review as Feedback } from '../types'
import Lab from '../Lab'
import { Card, Empty, Tabs, Tag, fixed, stamp } from './kit'
import './review.css'

function DecisionForm({ item, history, props, onSaved }: {
  item: Inspection, history: Feedback[], props: PageProps, onSaved: () => void
}) {
  const [choice, setChoice] = useState<Decision>(history[0]?.label ?? 'review')
  const [reason, setReason] = useState('')
  const [saved, setSaved] = useState(false)
  async function save() {
    if (!reason.trim()) return
    const result = await props.act('/review', {inspection:item.id, label:choice, reason:reason.trim()})
    if (!result) return
    setSaved(true)
    setReason('')
    onSaved()
  }
  return <Card title="Human judgement" right={<Tag value={item.decision}>Model · {item.decision}</Tag>}>
    <div className="cx-row">
      <code>{item.model} · {fixed(item.score)} / {fixed(item.threshold)}</code>
      <time dateTime={item.ts}>{stamp(item.ts)}</time>
    </div>
    {!!item.quality.length && <p className="cx-warn">Check image quality · {item.quality.join(' · ')}</p>}
    {props.state.workspace.role === 'viewer' ? <p>Recording a decision requires reviewer access or higher.</p> : <>
      <Tabs label="Reviewer label" options={['pass','review','fail']} value={choice}
        onPick={value => { setChoice(value); setSaved(false) }}/>
      <label className="cx-field">Reason for decision
        <textarea value={reason} maxLength={400} onChange={e => { setReason(e.target.value); setSaved(false) }}
          placeholder="Describe the visible evidence or why another view is needed."/>
      </label>
      <p>Review keeps the part in the queue. Each judgement adds a record and preserves the model prediction.</p>
      <button className="btn primary" disabled={props.busy || !reason.trim()} onClick={save}>
        <CircleCheck size={15}/> Save decision
      </button>
      {saved && <p role="status" className="cx-good">Decision recorded in activity.</p>}
    </>}
    <div className="cx-list">
      {history.map(row => <div key={row.id}>
        <div className="cx-row"><Tag value={row.label}/><time dateTime={row.ts}>{stamp(row.ts)}</time></div>
        <small className="cx-dim">{row.reviewer}</small><p>{row.reason}</p>
      </div>)}
    </div>
  </Card>
}

type Filter = 'pending'|'reviewed'|'all'

export default function Review(props: PageProps) {
  const { inspections, reviews } = props.state
  const requested = new URLSearchParams(location.search).get('id') ?? ''
  const latest = new Map<string, Feedback>()
  for (const row of reviews) if (!latest.has(row.inspection)) latest.set(row.inspection, row)
  const pending = inspections.filter(i => (latest.get(i.id)?.label ?? i.decision) === 'review' ||
    (i.decision === 'fail' && !latest.has(i.id)))
  const [filter, setFilter] = useState<Filter>(requested ? 'all' : 'pending')
  const [selected, setSelected] = useState(requested || pending[0]?.id || '')
  const group = filter === 'pending' ? pending : filter === 'reviewed' ? inspections.filter(i => latest.has(i.id)) : inspections
  const item = group.find(i => i.id === selected) ?? group[0]
  // Keep the decision form bound to the selected part as new stream events arrive.
  useEffect(() => { if (item?.id && !selected) setSelected(item.id) }, [item?.id, selected])
  useEffect(() => { if (requested) {setSelected(requested); setFilter('all')} }, [requested])
  return <>
    <div className="cx-row">
      <div><h3>{pending.length} awaiting review</h3><p>Suspicious or uncertain inspections · Newest first</p></div>
      <Tabs label="Review queue" value={filter} options={['pending','reviewed','all']} onPick={value => {
        setSelected('')
        setFilter(value)
      }}/>
    </div>
    {requested && !inspections.some(i => i.id === requested) && <p className="cx-warn">The requested inspection is unavailable in recent history.</p>}
    {item ? <div className="cx-split">
      <div className="cx-stack">
        <div className="cx-row"><code>{item.id}</code>
          <button className="btn small" onClick={() => props.go('/app/inspect?id=' + item.id)}>
            Open in lab <ArrowRight size={14}/>
          </button>
        </div>
        <Lab item={item} key={item.id}/>
        <DecisionForm key={'form-' + item.id} item={item} props={props} history={reviews.filter(r => r.inspection === item.id)}
          onSaved={() => { setFilter('all'); setSelected(item.id) }}/>
      </div>
      <Card title="Inspection queue" right={<code>{group.length}</code>}>
        <div className="cx-queue">
          {group.map(i => <button key={i.id} aria-pressed={i.id === item.id} onClick={() => setSelected(i.id)}>
            <img src={i.image} loading="lazy" alt=""/>
            <div><code>{i.id.slice(-8)}</code><p>{i.sample || 'Upload'} · {i.model}</p></div>
            <Tag value={latest.get(i.id)?.label ?? i.decision}/>
          </button>)}
        </div>
      </Card>
    </div> :
      <Card title="Inspection queue"><Empty>
        <p>{filter === 'reviewed' ? 'No decisions yet.' : filter === 'pending' ? 'There are no open cases.' : 'No inspections in this workspace yet.'}</p>
        <button className="btn" style={{marginTop:12}} onClick={() => props.go('/app/live')}><ScanLine size={15}/> Open live stream</button>
      </Empty></Card>}
  </>
}
