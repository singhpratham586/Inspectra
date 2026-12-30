import { useState } from 'react'
import { ArrowRight, RefreshCw, Save, ShieldCheck } from 'lucide-react'
import type { PageProps } from '../types'
import { Card, Tag, human, stamp } from './kit'
import { trainingHost } from './execution'

const roles: Record<string, string> = {
  owner: 'Manage the station, approve promotions and roll back models.',
  engineer: 'Train and evaluate models, approve references and run shadow comparisons.',
  reviewer: 'Inspect images, control the stream and record judgements.',
  viewer: 'Browse results, metrics and history with read-only access.',
}

function Station({ state, busy, act, go }: PageProps) {
  const { workspace, stream } = state
  const [name, setName] = useState(workspace.station)
  const viewer = workspace.role === 'viewer'
  return <Card title="Station" right={<Tag value={stream.status}/>}>
    <label className="cx-field">Station name
      <input value={name} onChange={e => setName(e.target.value)} maxLength={40} disabled={workspace.role !== 'owner'}/>
    </label>
    {workspace.role === 'owner' ?
      <button className="btn" disabled={busy || !name.trim() || name.trim() === workspace.station}
        onClick={() => act('/settings',{station:name.trim()})}><Save size={15}/> Save name</button> :
      <p>Only the owner can rename a station.</p>}
    <p>{state.dataset.category} · Synthetic camera · {workspace.active}</p>
    <label className="cx-field">Stream speed
      <select value={stream.speed} disabled={busy || viewer}
        onChange={e => act('/stream',{action:'configure',speed:Number(e.target.value)})}>
        {[0.5,1,2,4].map(speed => <option key={speed} value={speed}>{speed}×</option>)}
      </select>
    </label>
    <label className="cx-actions">
      <input type="checkbox" checked={stream.shift} disabled={busy || viewer}
        onChange={e => act('/stream',{action:'configure',shift:e.target.checked})}/>
      Simulate dim lighting and vibration
    </label>
    <button className="btn" onClick={() => go('/app/live')}>Open stream <ArrowRight size={14}/></button>
  </Card>
}

function Session({ state, act, busy, go }: PageProps) {
  const { workspace } = state
  const [confirm, setConfirm] = useState(false)
  async function reset() {
    if (await act('/reset', {})) go('/app/overview')
  }
  return <Card title="Session and retention" right={<Tag value="info">{workspace.demo ? 'Isolated demo' : 'Team'}</Tag>}>
    <code>{workspace.id}</code>
    <p>Session expires {stamp(workspace.expires)} local time.</p>
    {workspace.demo ? <>
      <p>This demo expires after {workspace.retention} hours. Reset removes this workspace’s images, feedback, jobs, custom models and history. Other visitors keep their own sessions.</p>
      {confirm ? <div className="cx-stack">
        <p className="cx-warn">Delete this demo and all of its saved decisions? This cannot be undone.</p>
        <div className="cx-actions">
          <button className="btn small cx-bad" disabled={busy} onClick={reset}>Delete my demo</button>
          <button className="btn small" onClick={() => setConfirm(false)}>Cancel</button>
        </div>
      </div> :
        <button className="btn" disabled={busy} onClick={() => setConfirm(true)}><RefreshCw size={14}/> Reset demo</button>}
    </> : <p>Team records persist after sign-out. Demo reset is unavailable in this workspace.</p>}
  </Card>
}

export default function Settings(props: PageProps) {
  const { state, act, busy } = props
  const { workspace } = state
  const host = trainingHost(workspace)
  return <div className="cx-cols">
    <div className="cx-stack">
      <Station key={workspace.station} {...props}/>
      <Session {...props}/>
    </div>
    <div className="cx-stack">
      <Card title="Access and roles" right={<Tag value="active">{human(workspace.role)}</Tag>}>
        {workspace.can_switch ? <>
          <label className="cx-field">Preview demo role
            <select value={workspace.role} disabled={busy} onChange={e => act('/settings',{role:e.target.value})}>
              {Object.keys(roles).map(role => <option key={role} value={role}>{human(role)}</option>)}
            </select>
          </label>
          <p>Role preview changes permissions in this demo. You can return to owner here at any time.</p>
        </> : <p>Team access follows the signed-in role. Permissions include the roles listed below each level.</p>}
        <div className="cx-list">{Object.entries(roles).map(([role, description]) =>
          <div key={role}>
            <h3>{human(role)} {role === workspace.role && <ShieldCheck className="cx-info" size={16}/>}</h3>
            <p>{description}</p>
          </div>)}</div>
      </Card>
      <Card title="Integrations">
        <div className="cx-list">
          <div className="cx-row"><span>Model provider</span><code>{human(workspace.provider)} CPU</code></div>
          <div className="cx-row"><span>Training</span><code>{host.label}{host.limit ? ' · ' + host.limit + ' s limit' : ''}</code></div>
          <div className="cx-row"><span>Team sign-in</span><code>{workspace.auth_enabled ? 'Configured' : 'Unconfigured'}</code></div>
          <div className="cx-row"><span>Investigation</span><code>{human(state.investigation.mode)}</code></div>
        </div>
        <p>Images stay on this service. No external language model or live machinery is connected.</p>
        {host.enabled ? <>
          <p>One experiment at a time · {state.jobs.length} of 4 slots used.{host.shared && ' The site allows two concurrent runs and 32 starts per rolling 24 hours.'}</p>
          <button className="btn" onClick={() => props.go('/app/training')}>Open training <ArrowRight size={14}/></button>
        </> : <p>Run experiments locally to train with the included recipes.</p>}
      </Card>
    </div>
  </div>
}
