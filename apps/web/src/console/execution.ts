import type { State } from '../types'

/** The server decides if this workspace can submit a fixed training recipe. */
export function trainingHost({ training, training_mode }: State['workspace']) {
  if (!training || training_mode === 'disabled') {
    return { enabled: false, label: 'Disabled', limit: null, shared: false }
  }
  if (training_mode === 'request') {
    return { enabled: true, label: 'Hosted CPU', limit: 90, shared: true }
  }
  return { enabled: true, label: 'CPU worker', limit: 180, shared: false }
}
