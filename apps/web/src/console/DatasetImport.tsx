import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ChevronUp,
  FolderOpen,
  ImagePlus,
  LockKeyhole,
  Plus,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import type { CustomDataset, DatasetKind, PageProps } from '../types'
import { groups, partition, plannedSplit } from './batches'
import { Tag } from './kit'

type Group = (typeof groups)[number]
type Progress = { kind: DatasetKind; saved: number; total: number }
const media = 'image/jpeg,image/png,image/webp'

function ImageGroup({
  group,
  dataset,
  editable,
  disabled,
  add,
  remove,
}: {
  group: Group
  dataset: CustomDataset
  editable: boolean
  disabled: boolean
  add: (group: Group, files: File[]) => void
  remove: (id: string) => void
}) {
  const [over, hover] = useState(false)
  const pick = useRef<HTMLInputElement>(null)
  const folder = useRef<HTMLInputElement>(null)
  const { kind, title, limit, hint } = group
  const items = dataset.items.filter((item) => item.kind === kind)
  const locked = disabled || !editable || items.length >= limit
  function choose(input: HTMLInputElement) {
    const selected = Array.from(input.files ?? [])
    input.value = ''
    if (selected.length) add(group, selected)
  }
  return (
    <section
      className={'cx-import-group' + (over ? ' over' : '')}
      onDragOver={(e) => {
        e.preventDefault()
        hover(!locked)
      }}
      onDragLeave={() => hover(false)}
      onDrop={(e) => {
        e.preventDefault()
        hover(false)
        if (!locked) add(group, Array.from(e.dataTransfer.files))
      }}
    >
      <div className="cx-row">
        <h3>{title}</h3>
        <code>
          {items.length} / {limit}
        </code>
      </div>
      {!dataset.frozen && <p>{hint}</p>}
      {editable && (
        <div className="cx-actions">
          <input
            hidden
            type="file"
            multiple
            ref={pick}
            disabled={locked}
            aria-label={title}
            accept={media}
            onChange={(e) => choose(e.currentTarget)}
          />
          <input
            hidden
            type="file"
            multiple
            ref={(el) => {
              folder.current = el
              el?.setAttribute('webkitdirectory', '')
            }}
            disabled={locked}
            aria-label={title + ' folder'}
            accept={media}
            onChange={(e) => choose(e.currentTarget)}
          />
          <button
            className="btn small"
            aria-label={'Choose ' + title.toLowerCase()}
            disabled={locked}
            onClick={() => pick.current?.click()}
          >
            <ImagePlus size={15} /> Files
          </button>
          <button
            className="btn small"
            aria-label={'Choose ' + title.toLowerCase() + ' folder'}
            disabled={locked}
            onClick={() => folder.current?.click()}
          >
            <FolderOpen size={15} /> Folder
          </button>
        </div>
      )}
      {!!items.length && (
        <div className="cx-thumbs">
          {items.map((item, index) => (
            <figure key={item.id} title={item.id + ' · ' + item.sha256}>
              <img loading={index < 4 ? 'eager' : 'lazy'} src={item.image} alt={title + ' ' + (index + 1)} />
              {editable && (
                <button
                  disabled={disabled}
                  aria-label={'Remove ' + title + ' ' + (index + 1)}
                  onClick={() => remove(item.id)}
                >
                  <X size={14} />
                </button>
              )}
              {dataset.frozen && <figcaption>{item.split === 'train' ? 'Train' : 'Validate'}</figcaption>}
            </figure>
          ))}
        </div>
      )}
      {dataset.frozen && !items.length && (
        <p>{kind === 'validation' ? 'Reserved from normal images.' : 'None supplied.'}</p>
      )}
    </section>
  )
}

export default function DatasetImport({ state, act, go, busy }: PageProps) {
  const params = new URLSearchParams(location.search)
  const open = params.get('import') === '1'
  const sets = state.datasets ?? []
  const canEdit = ['owner', 'engineer'].includes(state.workspace.role)
  const selected = params.get('dataset')
  const creating = canEdit && sets.length < 2 && (!sets.length || selected === 'new')
  const dataset = creating
    ? undefined
    : (sets.find((d) => d.id === selected) ?? sets.find((d) => !d.frozen) ?? sets[0])
  const [name, rename] = useState('')
  const [confirm, ask] = useState<'delete' | 'freeze' | null>(null)
  const [message, report] = useState('')
  const [progress, update] = useState<Progress>()
  const [failure, showError] = useState('')
  const cancelled = useRef(false)
  useEffect(
    () => () => {
      cancelled.current = true
    },
    [],
  )
  const locked = busy || !!progress
  const split = dataset && plannedSplit(dataset.items, dataset.frozen)
  const retained = !!dataset && state.jobs.some((job) => job.dataset_id === dataset.id)
  const path = '/datasets/' + dataset?.id
  const show = (key = '') => go('/app/datasets?import=1' + (key ? '&dataset=' + encodeURIComponent(key) : ''))

  async function create() {
    if (!name.trim() || locked) return
    const result = await act('/datasets', { name: name.trim() })
    if (result) show(result.id)
  }
  async function change(action: 'remove' | 'delete' | 'freeze', body = {}) {
    ask(null)
    report('')
    showError('')
    const result = await act(path + '/' + action, body)
    if (result && action === 'delete') show()
  }
  async function upload(group: Group, files: File[]) {
    if (!dataset || locked || !canEdit || dataset.frozen) return
    report('')
    showError('')
    cancelled.current = false
    let saved = 0
    try {
      const used = dataset.items.filter((item) => item.kind === group.kind).length
      const { batches, count, skipped } = partition(files, group.limit - used)
      for (const batch of batches) {
        if (cancelled.current) return
        update({ kind: group.kind, saved, total: count })
        const body = new FormData()
        body.set('kind', group.kind)
        for (const file of batch) body.append('files', file, file.name)
        // The workspace API helper refreshes signed thumbnails after each accepted batch.
        const result = await act(path + '/images', body)
        if (!result) {
          throw Error(
            'Upload stopped after ' +
              saved +
              ' of ' +
              count +
              '. Check the batch starting with ' +
              batch[0].name +
              ' for duplicates, incorrect dimensions or corrupt files. Retry only missing images.',
          )
        }
        saved += batch.length
      }
      report(
        group.title +
          ' · ' +
          saved +
          ' saved.' +
          (skipped ? ' Skipped ' + skipped + ' unsupported files.' : ''),
      )
    } catch (error) {
      showError((error as Error).message)
    } finally {
      update(undefined)
    }
  }
  return (
    <section className="cx-card cx-import">
      <div className="cx-row cx-import-bar">
        <div>
          <h3>
            Workspace datasets <code>{sets.length} / 2</code>
          </h3>
          <p>
            {canEdit
              ? 'Train on your own parts using normal images and optional validation examples.'
              : 'Owners and engineers can upload and freeze datasets.'}
          </p>
        </div>
        <button
          className={'btn ' + (open ? '' : 'primary')}
          disabled={locked || (!canEdit && !sets.length && !open)}
          aria-expanded={open}
          onClick={() => (open ? go('/app/datasets') : show())}
        >
          {open ? (
            <>
              <ChevronUp size={16} /> Close import
            </>
          ) : (
            <>
              <Upload size={16} /> {canEdit ? 'Upload dataset' : 'View datasets'}
            </>
          )}
        </button>
      </div>
      {open && (
        <div className="cx-body">
          {!!sets.length && (
            <div className="cx-actions">
              {sets.map((set) => (
                <button
                  key={set.id}
                  disabled={locked}
                  aria-pressed={dataset?.id === set.id}
                  className="btn small cx-set"
                  onClick={() => show(set.id)}
                >
                  {set.name} · {set.items.length}
                </button>
              ))}
              {canEdit && sets.length < 2 && !creating && (
                <button className="btn small" disabled={locked} onClick={() => show('new')}>
                  <Plus size={14} /> New dataset
                </button>
              )}
            </div>
          )}
          {canEdit && sets.length >= 2 && (
            <p>Both dataset slots are in use. Delete an unused dataset to create another.</p>
          )}
          <p>
            Images are private to this workspace.{' '}
            {state.workspace.demo && 'This demo expires after 24 hours. '}
            Only upload images you have permission to use.
          </p>
          {creating ? (
            <form
              className="cx-import-name"
              onSubmit={(e) => {
                e.preventDefault()
                void create()
              }}
            >
              <label className="cx-field">
                Dataset name
                <input
                  required
                  maxLength={64}
                  placeholder="e.g. Housing · Line 2"
                  value={name}
                  onChange={(e) => rename(e.target.value)}
                  disabled={locked}
                />
              </label>
              <button className="btn primary" disabled={locked || !name.trim()}>
                <Plus size={15} />
                Create dataset
              </button>
            </form>
          ) : dataset && split ? (
            <>
              <div className="cx-row">
                <div className="cx-actions">
                  <h3>{dataset.name}</h3>
                  <Tag value={dataset.frozen ? 'approved' : 'info'}>
                    {dataset.frozen ? 'Frozen' : 'Draft'}
                  </Tag>
                </div>
                {canEdit && (
                  <button className="btn small" disabled={locked || retained} onClick={() => ask('delete')}>
                    <Trash2 size={14} /> Delete dataset
                  </button>
                )}
              </div>
              {retained && (
                <p>
                  A training job uses this frozen version. Deletion is disabled to preserve the training
                  record.
                </p>
              )}
              {canEdit && !dataset.frozen && (
                <p>
                  Choose files, choose a folder or drop images into a group. Select distinct PNG, JPEG or WebP
                  stills, 64–4096 px per side, up to 8 MP and 3.75 MiB each. The server saves 128 × 128
                  grayscale views.
                </p>
              )}
              <div className="cx-group-grid">
                {groups.map((group) => (
                  <ImageGroup
                    key={group.kind}
                    group={group}
                    dataset={dataset}
                    editable={canEdit && !dataset.frozen}
                    disabled={locked || !!confirm}
                    add={upload}
                    remove={(id) => change('remove', { id })}
                  />
                ))}
              </div>
              {progress && (
                <div role="status">
                  <p>
                    Uploading {progress.kind} · {progress.saved} of {progress.total} saved
                  </p>
                  <progress aria-label="Images uploaded" max={progress.total} value={progress.saved} />
                </div>
              )}
              {failure && (
                <p role="alert" className="cx-bad">
                  {failure}
                </p>
              )}
              {message && (
                <p role="status" className="cx-good">
                  {message}
                </p>
              )}
              <div className="cx-import-summary">
                <div>
                  <h3>
                    {split.train} training · {split.validation} normal and {split.defects} defective
                    validation images
                  </h3>
                  {!dataset.frozen && (
                    <p>
                      {split.explicit
                        ? 'Only the separate validation groups are held out.'
                        : 'Without separate validation normals, 20% of the normal group is held out, rounded up.'}
                    </p>
                  )}
                  <p>Training uses only this dataset’s normal training images.</p>
                  {dataset.frozen && (
                    <details>
                      <summary>Dataset SHA-256</summary>
                      <code>{dataset.sha256}</code>
                    </details>
                  )}
                </div>
                {canEdit &&
                  !confirm &&
                  (dataset.frozen ? (
                    <button
                      className="btn primary"
                      onClick={() => go('/app/training?dataset=' + encodeURIComponent(dataset.id))}
                    >
                      Train on dataset <ArrowRight size={14} />
                    </button>
                  ) : (
                    <button
                      className="btn primary"
                      disabled={locked || !!split.blocked}
                      onClick={() => ask('freeze')}
                    >
                      <LockKeyhole size={15} /> Freeze dataset
                    </button>
                  ))}
              </div>
              {!dataset.frozen && split.blocked && <p className="cx-warn">{split.blocked}</p>}
              {confirm && (
                <div className="cx-stack" role="group" aria-label="Confirm dataset change">
                  <p className="cx-warn">
                    {confirm === 'freeze'
                      ? 'Lock these ' +
                        split.train +
                        ' training images and ' +
                        (split.validation + split.defects) +
                        ' validation images? You cannot change this split or add files afterward. Starting a training job prevents deletion.'
                      : 'Permanently delete ' +
                        dataset.name +
                        ' and its ' +
                        dataset.items.length +
                        ' images from this workspace?'}
                  </p>
                  <div className="cx-actions">
                    <button className="btn" disabled={locked} onClick={() => ask(null)}>
                      Cancel
                    </button>
                    <button
                      className={confirm === 'freeze' ? 'btn primary' : 'btn cx-bad'}
                      disabled={locked}
                      onClick={() => change(confirm)}
                    >
                      {confirm === 'freeze' ? 'Confirm split' : 'Confirm deletion'}
                    </button>
                  </div>
                </div>
              )}
            </>
          ) : (
            <p>No datasets are available.</p>
          )}
        </div>
      )}
    </section>
  )
}
