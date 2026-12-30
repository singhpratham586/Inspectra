export type Decision = 'pass' | 'review' | 'fail'
export interface Inspection {
  id: string
  ts: string
  model: string
  sample: string
  image: string
  heatmap: string
  score: number
  threshold: number
  decision: Decision
  latency: number
  width: number
  height: number
  quality: string[]
  regions: number[][]
  shadow?: { model: string; score: number; decision: Decision } | null
  stream: string | null
  shift: boolean
}
export interface Metrics {
  n: number
  auroc: number | null
  ap: number | null
  f1: number | null
  precision: number | null
  recall: number | null
  fpr: number
  fnr: number | null
  tn: number
  fp: number
  fn: number
  tp: number
  iou: number | null
  review_rate: number
  rows: { id: string; label: string; score: number; y: number }[]
}
export interface Model {
  id: string
  method: string
  custom?: boolean
  dataset_name?: string
  dataset_hash?: string
  calibration?: 'normal' | 'labelled'
  train_count: number
  references: string[]
  fit_seconds: number
  elapsed_seconds: number
  losses: number[]
  threshold: number
  sha256: string
  bytes: number
  dataset: string
  config: Record<string, any>
  validation: Metrics
  test: Metrics | null
  preprocess: string
  eligible: boolean
  blocked: string[]
  stage: 'active' | 'previous' | 'candidate' | 'shadow'
}
export interface Sample {
  id: string
  split: string
  label: string
  width: number
  height: number
  sha256: string
  image: string
}
export interface Dataset {
  id: string
  name: string
  license: string
  category: string
  source: string
  counts: Record<string, number>
}
export interface Job {
  id: string
  dataset_id: string | null
  ts: string
  model: string
  method: string
  status: 'queued' | 'running' | 'completed' | 'cancelled' | 'failed'
  progress: number
  logs: string[]
  error: string
  attempts: number
}
export interface Review {
  id: string
  inspection: string
  ts: string
  label: Decision
  reason: string
  reviewer: string
  model: string
}
export interface Audit {
  id: number
  ts: string
  type: string
  detail: string
  model: string
  inspection: string
}
export interface PublicData {
  models: Model[]
  dataset: Dataset
  samples: Sample[]
}
export type DatasetKind = 'normal' | 'validation' | 'defect'
export interface DatasetItem {
  id: string
  sha256: string
  kind: DatasetKind
  label: 'normal' | 'defect'
  split: 'train' | 'validation'
  image: string
}
export interface CustomDataset {
  id: string
  name: string
  frozen: boolean
  sha256: string
  items: DatasetItem[]
}
export interface State extends PublicData {
  datasets: CustomDataset[]
  workspace: {
    id: string
    role: string
    expires: string
    station: string
    active: string
    previous: string | null
    shadow: string | null
    demo: boolean
    auth_enabled: boolean
    training: boolean
    training_mode: 'request' | 'worker' | 'disabled'
    can_switch: boolean
    provider: string
    retention: number
  }
  references: { id: string; sha256: string; width: number; height: number; image: string; ts: string }[]
  inspections: Inspection[]
  reviews: Review[]
  jobs: Job[]
  events: Audit[]
  stream: { id: string; status: 'playing' | 'paused'; speed: number; shift: boolean; index: number }
  monitoring: {
    model: string
    n: number
    errors: number
    p50: number
    p95: number
    throughput: number
    quality: number
    scores: number[]
    reference: number[]
    drift: {
      status: 'insufficient' | 'stable' | 'alert'
      distance: number
      threshold: number
      minimum: number
      window: number
    }
    shadow: { n: number; disagreements: number }
    shift: { n: number; mean: number; normal_n: number; normal_mean: number }
  }
  investigation: {
    signals: {
      ts: string
      inspection: string
      lux: number
      vibration: number
      shift: boolean
      z: number
      decision: string
    }[]
    hypotheses: {
      title: string
      evidence: string
      missing: string
      check: string
      procedure: string
      inspections: string[]
    }[]
    procedures: { id: string; title: string; text: string }[]
    mode: string
  }
}
export interface PageProps {
  page: string
  state: State
  act: (path: string, body: object) => Promise<any>
  go: (path: string) => void
  busy: boolean
  model: Model
}
