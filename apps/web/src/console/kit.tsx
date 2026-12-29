import type { ReactNode } from 'react'
import { CircleAlert, CircleCheck, CircleDot, CircleX, Scan } from 'lucide-react'
import './console.css'

export const pct = (n?: number | null) => n == null ? '—' : (n * 100).toFixed(1) + '%'
export const fixed = (n?: number | null, d = 3) => n == null ? '—' : n.toFixed(d)
export const stamp = (date: string) => new Date(date).toLocaleString(undefined, {
  day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit',
})
export const method = (id: string) => id === 'patch' ? 'Patch memory' : 'Reconstruction'
export const human = (s: string) => s.replace(/[_.-]/g, ' ').replace(/^./, c => c.toUpperCase())

export function Card({ title, right, children }: {
  title: ReactNode
  right?: ReactNode
  children: ReactNode
}) {
  return <section className="cx-card">
    <div className="cx-row cx-head"><h2>{title}</h2>{right}</div>
    <div className="cx-body">{children}</div>
  </section>
}

export function Tag({ value, children }: { value: string, children?: ReactNode }) {
  const tone = ['pass','active','completed','stable','approved'].includes(value) ? 'good'
    : ['review','candidate','queued','insufficient','shadow','cancelled'].includes(value) ? 'warn'
    : ['fail','failed','alert','blocked'].includes(value) ? 'bad' : 'info'
  const Icon = { good: CircleCheck, warn: CircleAlert, bad: CircleX, info: CircleDot }[tone]
  return <span className={'cx-tag cx-' + tone}><Icon size={13}/>{children ?? human(value)}</span>
}

export function Tabs<T extends string>({ value, options, onPick, label }: {
  value: T
  options: readonly T[]
  onPick: (value: T) => void
  label: string
}) {
  return <div className="cx-tabs" role="group" aria-label={label}>
    {options.map(option =>
      <button key={option} aria-pressed={option === value} onClick={() => onPick(option)}>{human(option)}</button>
    )}
  </div>
}

export function Readings({ items }: { items: [ReactNode, ReactNode][] }) {
  return <dl className="cx-readings">{items.map(([label, value], index) =>
    <div key={index}><dt>{label}</dt><dd>{value}</dd></div>
  )}</dl>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="cx-empty"><Scan size={30}/><div>{children}</div></div>
}
