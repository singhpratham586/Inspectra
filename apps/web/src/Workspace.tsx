import { useEffect, useRef, useState, lazy, Suspense } from 'react'
import {
  Activity,
  ArrowUpRight,
  Boxes,
  ChartNoAxesCombined,
  ChevronDown,
  ClipboardCheck,
  Database,
  FileSearch,
  FlaskConical,
  History,
  LayoutDashboard,
  Menu,
  PanelLeft,
  Radio,
  ScanLine,
  Search,
  Settings2,
  X,
} from 'lucide-react'
import { Logo, Motion } from './main'
import { api } from './api'
import type { Audit, State } from './types'
import Operations from './Operations'
import './workspace.css'
const Console = lazy(() => import('./console'))
const routes = [
  ['overview', 'Overview', LayoutDashboard],
  ['inspect', 'Inspect image', ScanLine],
  ['live', 'Live inspection', Radio],
  ['review', 'Review queue', ClipboardCheck],
  ['datasets', 'Datasets', Database],
  ['training', 'Training', FlaskConical],
  ['models', 'Model registry', Boxes],
  ['evaluation', 'Evaluation', ChartNoAxesCombined],
  ['monitoring', 'Monitoring', Activity],
  ['investigate', 'Investigate', FileSearch],
  ['activity', 'Activity', History],
  ['settings', 'Settings', Settings2],
] as const
const current = () => location.pathname.split('/')[2] || 'overview'
export default function Workspace() {
  const [state, set] = useState<State>(),
    [busy, lock] = useState(false),
    [error, fail] = useState(''),
    [wsError, offline] = useState(''),
    [live, connect] = useState(false),
    [selection, choose] = useState(''),
    [page, route] = useState(current),
    [path, url] = useState(location.href)
  const [menu, open] = useState(false),
    [mini, collapse] = useState(localStorage.getItem('inspectra:mini') === 'true'),
    [filter, query] = useState('')
  const search = useRef<HTMLDialogElement>(null),
    seq = useRef(0),
    [stage, updateStage] = useState<Audit>()
  const hasJobs = state?.jobs.some((j) => j.status === 'queued' || j.status === 'running')
  const listen = page === 'live' || hasJobs || state?.stream.status === 'playing' || page === 'activity'
  const id = state?.workspace.id
  async function refresh() {
    const n = ++seq.current
    try {
      const s = await api<State>('/state')
      if (n === seq.current) {
        set(s)
        offline('')
      }
      return s
    } catch (e) {
      if (n === seq.current) offline((e as Error).message)
    }
  }
  async function act(path: string, body: object) {
    lock(true)
    fail('')
    try {
      const result = await api<any>(path, body)
      if (['/reset', '/signout', '/models'].includes(path)) choose('')
      await refresh()
      return result
    } catch (e) {
      fail((e as Error).message)
      return null
    } finally {
      lock(false)
    }
  }
  function navigate() {
    choose('')
    route(current())
    url(location.href)
    open(false)
    search.current?.close()
    window.scrollTo(0, 0)
  }
  function go(to: string) {
    history.pushState({}, '', to)
    navigate()
  }
  useEffect(() => {
    refresh().then(async (s) => {
      if (s && current() === 'live' && new URLSearchParams(location.search).has('demo')) {
        history.replaceState({}, '', location.pathname)
        if (s.stream.status === 'paused' && s.workspace.role !== 'viewer') {
          if (s.stream.index >= 120) await act('/stream', { action: 'restart' })
          void act('/stream', { action: 'play' })
        }
      }
    })
    function key(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault()
        search.current?.showModal()
      }
      if (e.key === 'Escape') open(false)
    }
    window.addEventListener('keydown', key)
    window.addEventListener('popstate', navigate)
    return () => {
      window.removeEventListener('keydown', key)
      window.removeEventListener('popstate', navigate)
    }
  }, [])
  useEffect(() => {
    if (!id) return
    let timer = 0,
      scheduled = false,
      events: EventSource | undefined,
      connected = false
    function sync() {
      if (scheduled) return
      scheduled = true
      timer = window.setTimeout(async () => {
        await refresh()
        scheduled = false
      }, 95)
    }
    if (listen && window.EventSource) {
      events = new EventSource('/api/events?after=' + (state?.events[0]?.id || 0))
      events.onopen = () => {
        connected = true
        connect(true)
      }
      events.onerror = () => {
        connected = false
        connect(false)
      }
      events.onmessage = (e) => {
        const a: Audit = JSON.parse(e.data)
        updateStage(a)
        if (!['acquire', 'preprocess', 'inference', 'localise'].includes(a.type)) sync()
      }
    }
    const poll = window.setInterval(
      () => {
        if (!document.hidden && (!connected || hasJobs)) sync()
      },
      listen ? 2300 : 45000,
    )
    function visible() {
      if (!document.hidden) sync()
    }
    document.addEventListener('visibilitychange', visible)
    return () => {
      events?.close()
      clearInterval(poll)
      clearTimeout(timer)
      connect(false)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [id, listen, hasJobs])
  const title = routes.find((r) => r[0] === page)?.[1] || 'Workspace'
  useEffect(() => {
    document.title = title + ' · Inspectra'
  }, [title])
  if (!state)
    return (
      <main className="loader stack">
        <Logo />
        {wsError ? (
          <>
            <p role="alert">{wsError}</p>
            <button className="btn" onClick={refresh}>
              Reconnect
            </button>
          </>
        ) : (
          <p role="status">Opening workspace…</p>
        )}
        <a className="link" href="/">
          Product overview
        </a>
      </main>
    )
  const w = state.workspace,
    params = new URL(path).searchParams,
    historical = state.inspections.find((i) => i.id === params.get('id')),
    target = page === 'inspect' && (selection || historical?.model || params.get('model')),
    model = state.models.find((m) => m.id === target) || state.models.find((m) => m.id === w.active)!
  const pending = state.inspections.filter((i) => {
    const r = state.reviews.find((r) => r.inspection === i.id)
    return r ? r.label === 'review' : i.decision !== 'pass'
  }).length
  const props = { state, model, page, busy, act, go }
  const match = (s: string) => s.toLowerCase().includes(filter.toLowerCase().trim())
  const links = routes.filter(([id, t]) => match(t + ' ' + id)),
    hits = state.inspections.filter((i) => match([i.id, i.sample, i.model, i.decision].join(' '))).slice(0, 6)
  return (
    <div className={'workspace' + (mini ? ' mini' : '') + (menu ? ' menu-open' : '')}>
      {menu && <button className="shade" aria-label="Close navigation" onClick={() => open(false)} />}
      <aside className="sidebar">
        <div className="row between side-head">
          <Logo />
          <button className="icon menu-switch" aria-label="Close sidebar" onClick={() => open(false)}>
            <X size={18} />
          </button>
        </div>
        <nav aria-label="Workspace">
          {routes.map(([id, label, Icon], i) => (
            <div key={id}>
              {[0, 4, 8].includes(i) && (
                <div className="eyebrow">
                  {i === 0 ? 'Inspection' : i === 4 ? 'Model engineering' : 'Operations'}
                </div>
              )}
              <a
                title={label}
                href={'/app/' + id}
                aria-current={page === id ? 'page' : undefined}
                onClick={(e) => {
                  if (!e.ctrlKey && !e.metaKey) {
                    e.preventDefault()
                    go('/app/' + id)
                  }
                }}
              >
                <Icon size={18} strokeWidth={1.65} />
                <span>{label}</span>
                {id === 'review' && pending > 0 && <small>{pending}</small>}
              </a>
            </div>
          ))}
        </nav>
        <div className="side-foot">
          <a href="/docs" target="_blank" rel="noreferrer" title="API documentation">
            <ArrowUpRight size={17} />
            <span>API documentation</span>
          </a>
          <button className="row" title="Workspace settings" onClick={() => go('/app/settings')}>
            <b>{w.role[0].toUpperCase()}</b>
            <span>
              {w.demo ? 'Demo workspace' : 'Team workspace'}
              <small>
                {w.role} · {w.id.slice(-6)}
              </small>
            </span>
            <ChevronDown size={14} />
          </button>
        </div>
      </aside>
      <div className="desk">
        <header className="tools row between">
          <div className="row">
            <button aria-label="Open navigation" className="menu-switch icon" onClick={() => open(true)}>
              <Menu size={20} />
            </button>
            <button
              className="desktop-switch icon"
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
              onClick={() => {
                collapse(!mini)
                localStorage.setItem('inspectra:mini', String(!mini))
              }}
            >
              <PanelLeft size={18} />
            </button>
            <button
              className="row workspace-name"
              title="Switch or configure workspace"
              onClick={() => go('/app/settings')}
            >
              {w.station}
              <ChevronDown size={14} />
            </button>
            <span className="tag">{w.demo ? 'Demo' : 'Team'}</span>
          </div>
          <div className="row tools-end">
            <button
              className="row search"
              aria-label="Search workspace"
              onClick={() => {
                query('')
                search.current?.showModal()
              }}
            >
              <Search size={16} />
              <span>Search</span>
              <kbd>Ctrl K</kbd>
            </button>
            <Motion />
            <span className={'row connection ' + (wsError ? 'fail' : 'pass')}>
              <i className="light" />
              <span>{wsError ? 'Offline' : live ? 'Connected' : listen ? 'Polling' : 'Online'}</span>
            </span>
          </div>
        </header>
        <div className="deskbody">
          <div className="page-title row between wrap">
            <div>
              <div className="eyebrow">
                {page === 'inspect' && model.custom
                  ? 'Private dataset · ' + model.dataset_name
                  : ['datasets', 'training', 'evaluation', 'models'].includes(page)
                    ? 'Model engineering'
                    : state.dataset.name + ' · Synthetic'}
              </div>
              <h1>{title}</h1>
            </div>
            <div className="row">
              <span className="muted">{page === 'inspect' ? 'Inspect with' : 'Active model'}</span>
              {page === 'inspect' ? (
                <select
                  aria-label="Inspection model"
                  value={model.id}
                  onChange={(e) => choose(e.target.value)}
                >
                  {state.models.map((m) => (
                    <option value={m.id} key={m.id}>
                      {m.dataset_name ? m.dataset_name + ' · ' + m.id : m.id}
                    </option>
                  ))}
                </select>
              ) : (
                <button className="btn small mono" onClick={() => go('/app/models')}>
                  {w.active} <ArrowUpRight size={14} />
                </button>
              )}
            </div>
          </div>
          {(wsError || error) && (
            <div className="issue row between" role="alert">
              <span>{wsError || error}</span>
              {wsError ? (
                <button className="btn small" onClick={refresh}>
                  Reconnect
                </button>
              ) : (
                <button className="icon" aria-label="Dismiss" onClick={() => fail('')}>
                  <X size={16} />
                </button>
              )}
            </div>
          )}
          <Suspense fallback="Loading tools…">
            <div key={path + id} className="in">
              {['overview', 'inspect', 'live'].includes(page) ? (
                <Operations {...props} stage={stage} pending={pending} />
              ) : (
                <Console {...props} />
              )}
            </div>
          </Suspense>
        </div>
      </div>
      <dialog className="finder" ref={search}>
        <div className="row">
          <Search size={17} />
          <input
            autoFocus
            value={filter}
            className="fill"
            placeholder="Find a page, specimen, decision or run"
            onChange={(e) => query(e.target.value)}
          />
          <button className="icon" aria-label="Close" onClick={() => search.current?.close()}>
            <X size={18} />
          </button>
        </div>
        {links.map(([id, label, Icon]) => (
          <button key={id} onClick={() => go('/app/' + id)}>
            <Icon size={16} />
            {label}
          </button>
        ))}
        {hits.map((i) => (
          <button key={i.id} onClick={() => go('/app/inspect?id=' + i.id)}>
            {i.sample} · {i.decision}
            <code>{i.id}</code>
          </button>
        ))}
        {!links.length && !hits.length && <p>No matching pages or inspections.</p>}
      </dialog>
    </div>
  )
}
