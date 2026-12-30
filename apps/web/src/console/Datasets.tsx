import { useEffect, useState } from 'react'
import { ArrowRight, ChevronLeft, ChevronRight, FileImage, LockKeyhole } from 'lucide-react'
import type { PageProps } from '../types'
import { Card, Empty, Readings, Tabs, Tag, human } from './kit'
import DatasetImport from './DatasetImport'
import './datasets.css'

type Preview = {
  width: number, height: number, sha256: string, format: string, url: string, file: File
  quality: { blur: boolean, dark: boolean }
}

function ImportPreview({ act, busy, state }: PageProps) {
  const [preview, setPreview] = useState<Preview>()
  const [message, setMessage] = useState('')
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview.url) }, [preview])
  async function validate(file: File) {
    setPreview(undefined)
    if (file.size > 5 * 1024 * 1024) {
      setMessage('This file exceeds 5 MiB. Choose a smaller image.')
      return
    }
    const body = new FormData()
    body.set('file', file)
    setMessage('Validating…')
    const valid = await act('/preview', body)
    if (valid) {
      setMessage('')
      setPreview({ ...valid, file, url: URL.createObjectURL(file) })
    } else setMessage('Validation failed. Check the format, file size and dimensions.')
  }
  const refs = state.references ?? []
  const canApprove = ['owner', 'engineer'].includes(state.workspace.role)
  const invalid = preview?.quality.dark || preview?.quality.blur
  async function approve() {
    if (!preview) return
    const body = new FormData()
    body.set('file', preview.file)
    const created = await act('/references', body)
    if (created) {
      setMessage('Registered ' + created.id + ' for future experiments.')
      setPreview(undefined)
    }
  }
  return <Card title="Import preview" right={<FileImage size={17}/>}>
    <p>Check one PNG, JPEG or WebP still without changing the registered dataset. Limit 5 MiB, 64–4096 px per side and 8 MP.</p>
    {state.workspace.role === 'viewer' ? <p>Preview requires reviewer access or higher.</p> :
      <input aria-label="Validate a single image" type="file" accept="image/png,image/jpeg,image/webp" disabled={busy}
        onChange={e => {
          const file = e.currentTarget.files?.[0]
          if (file) void validate(file)
          e.currentTarget.value = ''
        }}/>}
    {message && <p role="status">{message}</p>}
    {preview && <div className="cx-stack">
      <img className="cx-preview" src={preview.url} alt="Validated file"/>
      <div className="cx-row"><Tag value="pass">Valid {preview.format}</Tag><code>{preview.width} × {preview.height} px</code></div>
      <details><summary>File SHA-256</summary><code>{preview.sha256}</code></details>
      {invalid ? <p className="cx-warn">Choose a brighter, sharper image before approving this part.</p> : canApprove ? <>
        <p>Approve only a correctly aligned, defect-free flange. Future Flange-256 experiments include this reference. Workspace datasets stay separate.</p>
        <button className="btn primary small" disabled={busy || refs.length >= 6} onClick={approve}>Approve as normal reference</button>
      </> : <p>Only owners and engineers can approve new normal references.</p>}
    </div>}
    <p>Approved references · {refs.length} / 6{refs.length >= 6 && ' · Workspace limit reached'}</p>
    {refs.map(ref => <details key={ref.id}>
      <summary>{ref.id} · {ref.width} × {ref.height} px</summary>
      <img className="cx-preview" src={ref.image} alt="Approved normal part"/><code>{ref.sha256}</code>
    </details>)}
  </Card>
}

export default function Datasets(props: PageProps) {
  const { dataset, samples } = props.state
  const [split, setSplit] = useState('demo')
  const [label, setLabel] = useState('')
  const [page, setPage] = useState(0)
  const [selected, setSelected] = useState('')
  const group = samples.filter(s => s.split === split)
  const rows = group.filter(s => !label || s.label === label)
  const size = 12
  const grid = rows.slice(page * size, (page + 1) * size)
  const item = grid.find(s => s.id === selected) ?? grid[0]
  const uses: Record<string,string> = {
    train: 'Normal reference parts for reconstruction training and memory fitting.',
    validation: 'Threshold selection and comparison. Labels identify the generated defect type.',
    test: 'Final evaluation only. Model weights and thresholds are frozen before scoring.',
    demo: 'Interactive examples for live inference, including acquisition faults.',
  }
  return <>
    <DatasetImport {...props}/>
    <div className="cx-row">
      <div><h3>{dataset.name} · {dataset.category}</h3><code className="cx-dim">{dataset.id}</code></div>
      <span className="cx-actions cx-dim"><LockKeyhole size={15}/> Read-only version</span>
    </div>
    <Readings items={Object.entries(dataset.counts).map(([name, n]) => [human(name), n])}/>
    <div className="cx-split">
      <Card title="Specimens" right={<span className="cx-tagline">Synthetic · {dataset.id}</span>}>
        <Tabs label="Sample split" value={split} options={Object.keys(dataset.counts)}
          onPick={key => { setSplit(key); setLabel(''); setPage(0) }}/>
        <p>{uses[split]}</p>
        {group.length ? <>
          <div className="cx-row">
            <select aria-label="Filter specimens by label" value={label} onChange={e => { setLabel(e.target.value); setPage(0) }}>
              <option value="">All labels</option>
              {[...new Set(group.map(s => s.label))].map(s => <option key={s} value={s}>{human(s)}</option>)}
            </select>
            <span className="cx-dim">{rows.length} images</span>
          </div>
          <div className="cx-specimens">{grid.map(s =>
            <button key={s.id} aria-pressed={s.id === item.id} onClick={() => setSelected(s.id)}>
              <img src={s.image} alt="" loading="lazy"/>
              <code>{s.id}</code><small>{human(s.label)}</small>
            </button>)}
          </div>
          {rows.length > size && <div className="cx-row">
            <button className="btn small" disabled={!page} onClick={() => setPage(page-1)}><ChevronLeft size={14}/> Previous</button>
            <code>{page+1} / {Math.ceil(rows.length / size)}</code>
            <button className="btn small" disabled={(page+1)*size >= rows.length} onClick={() => setPage(page+1)}>Next <ChevronRight size={14}/></button>
          </div>}
          {item && <div className="cx-stack">
            <div className="cx-row">
              <code>{item.id} · {item.width} × {item.height} px</code>
              <button className="btn small" onClick={() => props.go('/app/inspect?sample=' + encodeURIComponent(item.id))}>
                Inspect selected <ArrowRight size={14}/>
              </button>
            </div>
            <details><summary>Pixel SHA-256</summary><code>{item.sha256}</code></details>
          </div>}
        </> : <Empty>No images available for this split.</Empty>}
      </Card>
      <div className="cx-stack">
        <Card title="Provenance">
          <p><strong>{dataset.source}</strong><br/>{dataset.license}</p>
          <p>Independent seeds and batch IDs separate each split. The manifest checks pixel hashes and high-frequency texture similarity to help catch duplicates.</p>
          <p>Scratches, dents and stains have synthetic masks. Blur and lighting shifts represent camera conditions.</p>
          <button className="btn" onClick={() => props.go('/app/training')}>View training <ArrowRight size={15}/></button>
        </Card>
        <ImportPreview {...props}/>
      </div>
    </div>
  </>
}
