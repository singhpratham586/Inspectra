import { createRoot } from 'react-dom/client'
import { lazy, Suspense, useState } from 'react'
import { Pause, Play, CircleAlert, CheckCircle2, XCircle } from 'lucide-react'
import './theme.css'
import type { Decision } from './types'
const Home = lazy(() => import('./Home'))
const Workspace = lazy(() => import('./Workspace'))
export function Logo() {
  return (
    <a className="logo" href="/" aria-label="Inspectra home">
      INSPECTRA
    </a>
  )
}
export function Badge({ value }: { value: Decision }) {
  const Icon = value === 'pass' ? CheckCircle2 : value === 'fail' ? XCircle : CircleAlert
  return (
    <span className={'tag ' + value}>
      <Icon size={14} />
      {value === 'pass' ? 'Pass' : value === 'fail' ? 'Fail' : 'Review'}
    </span>
  )
}
export function Motion() {
  const [still, setStill] = useState(document.documentElement.dataset.still === 'true')
  const system = matchMedia('(prefers-reduced-motion:reduce)').matches
  const label = system ? 'Motion off in system settings' : still ? 'Enable motion' : 'Pause motion'
  return (
    <button
      className="icon"
      disabled={system}
      title={label}
      aria-label={label}
      onClick={() => {
        document.documentElement.dataset.still = String(!still)
        localStorage.setItem('inspectra:still', String(!still))
        setStill(!still)
      }}
    >
      {still || system ? <Play size={16} /> : <Pause size={16} />}
    </button>
  )
}
document.documentElement.dataset.still = localStorage.getItem('inspectra:still') || 'false'
createRoot(document.getElementById('root')!).render(
  <Suspense
    fallback={
      <div style={{ padding: 40 }}>
        <Logo />
        <p className="muted">Opening station…</p>
      </div>
    }
  >
    {location.pathname.startsWith('/app') ? <Workspace /> : <Home />}
  </Suspense>,
)
