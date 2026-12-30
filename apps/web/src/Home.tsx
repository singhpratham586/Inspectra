import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  Box,
  Camera,
  ChevronRight,
  CirclePlay,
  Database,
  FileCode2,
  Focus,
  Layers3,
  Menu,
  Network,
  RefreshCw,
  ScanLine,
  Cpu,
  Server,
  SlidersHorizontal,
  UserCheck,
  X,
} from 'lucide-react'
import type { Inspection, PublicData } from './types'
import { api } from './api'
import { Logo, Motion, Badge } from './main'
import './home.css'
const Lab = lazy(() => import('./Lab'))
const Station = lazy(() => import('./Station'))
const github = 'https://github.com/singhpratham586/Inspectra'
const demo = '/app/live?demo=1'
const nav = [
  ['Overview', '#overview'],
  ['How it works', '#workflow'],
  ['Model performance', '#performance'],
  ['Architecture', '#architecture'],
]
export function SignIn({ close }: { close: () => void }) {
  const [error, setError] = useState(''),
    [pending, wait] = useState(false)
  const ref = useRef<HTMLDialogElement>(null)
  const [enabled, allow] = useState<boolean>()
  useEffect(() => {
    ref.current?.showModal()
    api<{ workspace: { auth_enabled: boolean } }>('/state')
      .then((s) => allow(s.workspace.auth_enabled))
      .catch((e) => setError(e.message))
  }, [])
  return (
    <dialog ref={ref} onClose={close}>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault()
          wait(true)
          try {
            await api('/signin', { token: new FormData(e.currentTarget).get('token') })
            location.href = '/app/overview'
          } catch (e) {
            setError((e as Error).message)
            wait(false)
          }
        }}
      >
        <div className="row between">
          <h2>Team sign in</h2>
          <button type="button" className="icon" aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        <p className="muted">
          {enabled === false
            ? 'Team sign-in is disabled on this installation. Start a private demo workspace to use the inspection tools.'
            : enabled
              ? 'Use your team access token or continue with an isolated demo.'
              : 'Checking team access…'}
        </p>
        {enabled && (
          <label className="stack" style={{ gap: 6 }}>
            Access token
            <input name="token" autoComplete="current-password" required type="password" />
          </label>
        )}
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        {enabled && (
          <button disabled={pending} className="btn primary">
            Sign in
          </button>
        )}
        <a className={enabled ? 'btn' : 'btn primary'} href={demo}>
          Continue with demo <ArrowRight size={16} />
        </a>
      </form>
    </dialog>
  )
}
function Header() {
  const [menu, toggle] = useState(false),
    [login, signIn] = useState(false)
  const [active, setActive] = useState('#overview')
  useEffect(() => {
    const update = () => {
      const items = nav.filter(
        ([, id]) => (document.querySelector(id)?.getBoundingClientRect().top ?? Infinity) < 180,
      )
      setActive(items.at(-1)?.[1] || '#overview')
    }
    update()
    window.addEventListener('scroll', update)
    return () => window.removeEventListener('scroll', update)
  }, [])
  return (
    <>
      <header className="mast">
        <div className="home-width row between">
          <Logo />
          <nav className={menu ? 'opened' : ''} aria-label="Main navigation">
            {nav.map(([title, id]) => (
              <a
                key={id}
                aria-current={active === id ? 'location' : undefined}
                href={id}
                onClick={() => toggle(false)}
              >
                {title}
              </a>
            ))}
            <button
              className="mobile"
              onClick={() => {
                toggle(false)
                signIn(true)
              }}
            >
              Sign in
            </button>
          </nav>
          <div className="row mast-actions">
            <button className="signin" onClick={() => signIn(true)}>
              Sign in
            </button>
            <a className="btn primary" href={demo}>
              Launch demo <ArrowUpRight size={17} />
            </a>
            <button
              className="icon mobile"
              aria-label="Navigation menu"
              aria-expanded={menu}
              onClick={() => toggle(!menu)}
            >
              {menu ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      {login && <SignIn close={() => signIn(false)} />}
    </>
  )
}
function Hero({ active }: { active?: string }) {
  const [orbit, switchView] = useState(false)
  const hero = useRef<HTMLElement>(null)
  function parallax(x: number, y: number) {
    if (
      document.documentElement.dataset.still === 'true' ||
      matchMedia('(prefers-reduced-motion:reduce)').matches
    )
      return
    hero.current?.style.setProperty('--dx', x + 'px')
    hero.current?.style.setProperty('--dy', y + 'px')
  }
  return (
    <section
      ref={hero}
      className="hero"
      id="overview"
      onPointerMove={(e) => {
        if (e.pointerType === 'mouse')
          parallax((e.clientX / innerWidth - 0.5) * 8, (e.clientY / innerHeight - 0.5) * 6)
      }}
      onPointerLeave={() => parallax(0, 0)}
    >
      <div className="machine">
        {orbit ? (
          <Suspense fallback={<p className="station-load">Loading station geometry…</p>}>
            <Station />
          </Suspense>
        ) : (
          <>
            <div
              className="photo"
              role="img"
              aria-label="Illustration of a vision camera scanning a machined steel flange"
            />
            <div className="sight" aria-hidden="true">
              <i />
              <i />
              <i />
              <i />
              <span>+</span>
            </div>
            <div className="callout mono">
              <b />
              Vision sensor<span>CAM 01</span>
            </div>
          </>
        )}
      </div>
      <div className="hero-inner home-width">
        <div className="hero-copy in">
          <div className="kicker">Industrial visual inspection</div>
          <h1>
            See the defects
            <br />
            your line <em>misses.</em>
          </h1>
          <p>
            Inspectra detects surface anomalies, flags uncertain parts for human review, and measures how each
            model performs.
          </p>
          <div className="row hero-cta">
            <a className="btn primary" href={demo}>
              Launch demo <ArrowRight size={19} />
            </a>
            <a className="btn ghost" href="#inspection">
              <CirclePlay size={19} strokeWidth={1.6} /> Try an inspection
            </a>
          </div>
        </div>
        <div className="hero-meta row between">
          <div className="row statusline mono">
            <span className={active ? 'pass light' : 'review light'} />
            <span className="status-message">{active ? 'Model online' : 'Connecting'}</span>
            <span className="sep" />
            {active || 'Station 01'}
            <span className="sep" />
            <span>Synthetic data</span>
          </div>
          <div className="row view-tools">
            <span className="eyebrow">Station illustration</span>
            <button className="btn small ghost" onClick={() => switchView(!orbit)}>
              {orbit ? <Camera size={16} /> : <Box size={16} />}
              {orbit ? '2D view' : 'Explore 3D'}
            </button>
            <Motion />
          </div>
        </div>
      </div>
    </section>
  )
}
const names: Record<string, string> = {
  normal: 'Normal',
  scratch: 'Scratch',
  stain: 'Stain',
  dent: 'Dent',
  blur: 'Blurred',
  shift: 'Lighting shift',
}
function Preview({ data }: { data?: PublicData }) {
  const [sample, choose] = useState('scratch'),
    [item, set] = useState<Inspection>(),
    [error, fail] = useState(''),
    [pending, wait] = useState(false)
  const anchor = useRef<HTMLElement>(null)
  const [ready, enable] = useState(false)
  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          enable(true)
          io.disconnect()
        }
      },
      { rootMargin: '300px' },
    )
    io.observe(anchor.current!)
    return () => io.disconnect()
  }, [])
  async function run(key: string) {
    choose(key)
    wait(true)
    fail('')
    set(undefined)
    try {
      set(await api<Inspection>('/preview/' + key))
    } catch (e) {
      fail((e as Error).message)
    } finally {
      wait(false)
    }
  }
  useEffect(() => {
    if (ready) void run(sample)
  }, [ready])
  return (
    <section ref={anchor} id="inspection" className="home-width area inspection">
      <div className="row between wrap title-row">
        <div>
          <div className="kicker">Interactive preview</div>
          <h2>Inspection lab</h2>
        </div>
        <a href="/app/inspect" className="link">
          Open workspace <ArrowUpRight size={17} />
        </a>
      </div>
      <div className="bench">
        <div className="bench-top row between wrap">
          <div className="row">
            <ScanLine color="var(--accent)" size={20} />
            <h3>Steel flange</h3>
            <span className="sep" /> <span className="muted mono">CAM 01</span>
          </div>
          <div className="row">
            <span className="light" style={{ color: 'var(--accent)' }} />{' '}
            <span className="mono">On-demand inference</span>
          </div>
        </div>
        <div className="bench-grid">
          <div className="bench-view">
            {item ? (
              <Suspense fallback="Loading viewer…">
                <Lab key={item.id} item={item} compact />
              </Suspense>
            ) : (
              <div className="bench-wait">
                <img loading="lazy" alt="" src={'/api/samples/' + sample} />
                <p role="status">{error || 'Running registered detector…'}</p>
              </div>
            )}
          </div>
          <div className="bench-data stack">
            <div className="eyebrow">Select a specimen</div>
            <div className="sample-list">
              {(data?.samples || [])
                .filter((s) => s.id !== 'shift')
                .map((s) => (
                  <button
                    disabled={pending}
                    key={s.id}
                    aria-pressed={sample === s.id}
                    onClick={() => run(s.id)}
                  >
                    <img loading="lazy" src={s.image} alt="" />
                    {names[s.id]}
                  </button>
                ))}
            </div>
            {item && (
              <div key={item.id} className="in stack" aria-live="polite">
                <div className="row between">
                  <h3>Model decision</h3>
                  <Badge value={item.decision} />
                </div>
                <div>
                  <div className="row between">
                    <span className="muted">Anomaly score</span>
                    <strong className="mono">{item.score.toFixed(3)}</strong>
                  </div>
                  <div className={'score ' + item.decision}>
                    <div style={{ width: item.score * 100 + '%' }} />
                    <i style={{ left: item.threshold * 100 + '%' }} />
                  </div>
                  <div className="muted mono" style={{ fontSize: 12 }}>
                    Threshold {item.threshold.toFixed(3)} · 0–1 scale
                  </div>
                </div>
                <div className="row between">
                  <span className="muted">Model</span>
                  <code>{item.model}</code>
                </div>
                <div className="row between">
                  <span className="muted">Inference time</span>
                  <code>{item.latency.toFixed(1)} ms</code>
                </div>
                <p className="muted">
                  {item.quality.length
                    ? 'Image quality flagged for review • ' + item.quality.join(', ')
                    : item.decision === 'fail'
                      ? 'The score exceeds the threshold. Inspect the highlighted area before deciding.'
                      : item.decision === 'pass'
                        ? 'Below the decision threshold. Small or unfamiliar defects can still be missed.'
                        : 'Near the threshold. A reviewer should inspect this part.'}
                </p>
              </div>
            )}
            <button className="btn" disabled={pending} onClick={() => run(sample)}>
              <RefreshCw size={15} />
              Replay inspection
            </button>
            <small className="muted">Synthetic specimen · Runs now without saving to a workspace.</small>
          </div>
        </div>
      </div>
    </section>
  )
}
const stages = [
  [
    Camera,
    'Acquisition',
    'Start with a registered camera view',
    'A simulated station supplies a 256 × 256 image of one machined flange. Each synthetic image has a known label and source seed.',
    'RGB image',
  ],
  [
    SlidersHorizontal,
    'Preprocessing',
    'Check the frame before scoring',
    'Correct orientation, measure brightness and sharpness, and resample the full field to a 128 × 128 grayscale array.',
    'Normalized luma',
  ],
  [
    Cpu,
    'Inference',
    'Compare local features',
    'The patch detector measures distance to a bank of normal features. A separate reconstruction model provides a learned baseline.',
    'Image score',
  ],
  [
    Focus,
    'Localization',
    'Project evidence onto the part',
    'Resample the patch map back into source coordinates. Highlight the region above the calibrated localization threshold.',
    'Native heatmap',
  ],
  [
    UserCheck,
    'Human review',
    'Record a second opinion',
    'Inspect flagged images, adjust the overlay and add a reasoned judgement. The original prediction stays in the audit trail.',
    'Attributed decision',
  ],
  [
    Layers3,
    'Feedback',
    'Validate before promotion',
    'Fit a new candidate using approved references. Compare both models on the same validation split before changing the active version.',
    'Version history',
  ],
] as const
const nodes = [
  [
    Network,
    'Web console',
    'The browser sends one image per inspection. An isolated session scopes decisions, uploads, controls and history.',
  ],
  [
    Server,
    'Inference API',
    'FastAPI validates inputs and reads a verified model build. Events stream back to the console, with polling for interrupted connections.',
  ],
  [
    Database,
    'Evidence store',
    'PostgreSQL stores deployed sessions and signed media references. Local installations use SQLite and private files. Score shifts trigger investigation.',
  ],
  [
    Cpu,
    'Training worker',
    'Train on your own product images or the built-in flange dataset. Check a saved model on held-out images before inspecting new parts.',
  ],
  [
    Layers3,
    'Model registry',
    'Only approved versions can replace the active model. A shadow model receives the same frames for comparison. Rollback preserves history.',
  ],
] as const
function Details({ data }: { data?: PublicData }) {
  const [step, select] = useState(0),
    [node, activate] = useState(0)
  const Stage = stages[step][0]
  return (
    <>
      <section className="home-width area reveal" id="workflow">
        <div className="kicker">How it works</div>
        <h2>From camera to decision</h2>
        <div className="stages">
          {stages.map(([Icon, label], i) => (
            <button key={label} aria-pressed={i === step} onClick={() => select(i)}>
              <Icon size={22} />
              <span>{label}</span>
              <code>0{i + 1}</code>
            </button>
          ))}
        </div>
        <div className="walk row between" key={step}>
          <div className="in">
            <span className="eyebrow">Walkthrough · 0{step + 1} / 06</span>
            <h3>{stages[step][2]}</h3>
            <p>{stages[step][3]}</p>
          </div>
          <div className="walk-output">
            <Stage size={34} strokeWidth={1.35} />
            <ChevronRight size={16} />
            <code>{stages[step][4]}</code>
          </div>
        </div>
      </section>
      <section className="home-width area reveal" id="performance">
        <div className="kicker">Model performance</div>
        <h2>Two detectors, one held-out test</h2>
        {data?.models.every((m) => m.test) ? (
          <>
            <p>
              Recorded evaluation · {data.dataset.name} · {data.models[0].test?.n} synthetic images · CPU ·
              128 × 128 input
            </p>
            <div className="benchmark">
              <table>
                <thead>
                  <tr>
                    {[
                      'Version',
                      'AUROC',
                      'Precision',
                      'Recall',
                      'F1',
                      'False alarms',
                      'Misses',
                      'Mask IoU',
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.models.map((m) => {
                    const t = m.test!
                    return (
                      <tr key={m.id}>
                        <td>{m.id}</td>
                        {[t.auroc, t.precision, t.recall, t.f1].map((x, i) => (
                          <td key={i}>{x?.toFixed(3) ?? '—'}</td>
                        ))}
                        <td>{t.fp}</td>
                        <td>{t.fn}</td>
                        <td>{t.iou?.toFixed(3) ?? '—'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <p>
              Binary decisions use thresholds fixed on validation data. Human review is measured separately.
              These results apply only to the synthetic benchmark.
            </p>
          </>
        ) : (
          <p>
            Waiting for the evaluation artifacts. No metrics are shown until both models have test results.
          </p>
        )}
        <a href="/app/evaluation" className="link">
          Compare validation thresholds <ArrowRight size={16} />
        </a>
      </section>
      <section className="home-width area reveal" id="architecture">
        <div className="kicker">Architecture</div>
        <h2>Inside the inspection system</h2>
        <div className="nodes">
          {nodes.map(([Icon, label], i) => (
            <button key={i} aria-pressed={node === i} onClick={() => activate(i)}>
              <Icon size={24} />
              {label}
            </button>
          ))}
        </div>
        <div className="node-info in" key={node}>
          <h3>{nodes[node][1]}</h3>
          <p>{nodes[node][2]}</p>
        </div>
        <a href="/docs" className="link">
          <FileCode2 size={17} /> Explore API documentation <ArrowUpRight size={16} />
        </a>
      </section>
    </>
  )
}
export default function Home() {
  const [data, set] = useState<PublicData>(),
    [error, fail] = useState('')
  useEffect(() => {
    api<PublicData>('/public')
      .then(set)
      .catch((e) => fail(e.message))
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) e.target.classList.add('in')
    })
    document.querySelectorAll('.reveal').forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [])
  return (
    <div className="home">
      <Header />
      <main>
        <Hero active={data?.models.find((m) => m.stage === 'active')?.id} />
        {error && (
          <p role="alert" className="home-width error">
            {error}{' '}
            <button className="link" onClick={() => location.reload()}>
              Retry
            </button>
          </p>
        )}
        <Preview data={data} />
        <Details data={data} />
        <section className="closing">
          <div className="home-width row wrap between">
            <h2>Run your first inspection.</h2>
            <a className="btn primary" href={demo}>
              Launch demo <ArrowRight size={17} />
            </a>
          </div>
        </section>
      </main>
      <footer className="home-width row wrap between">
        <Logo />
        <p>By Pratham Singh Bisht</p>
        <div className="row wrap">
          <a href={github}>GitHub ↗</a>
          <a href={github + '/blob/main/docs/demo.md'}>Demo guide</a>
          <a href={github + '/blob/main/docs/assets.md'}>Assets & licenses</a>
        </div>
      </footer>
    </div>
  )
}
