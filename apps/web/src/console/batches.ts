import type { DatasetItem } from '../types'

export const groups = [
  {
    kind: 'normal',
    title: 'Normal images',
    limit: 128,
    hint: 'Required · 8–128 aligned, defect-free parts.',
  },
  {
    kind: 'validation',
    title: 'Validation normals',
    limit: 32,
    hint: 'Optional · 2–32 additional normal parts.',
  },
  {
    kind: 'defect',
    title: 'Validation defects',
    limit: 32,
    hint: 'Optional · Up to 32 known defects for validation only.',
  },
] as const

// Leave room for multipart headers under the server's 4 MiB request limit.
const budget = 3.75 * 1024 * 1024
export function partition(files: File[], slots: number) {
  const accepted = files.filter((file) => /^(image\/(png|jpeg|webp))$/i.test(file.type))
  if (!accepted.length)
    throw Error('Choose PNG, JPEG or WebP files. Use the folder picker to import a directory.')
  if (accepted.length > slots) throw Error('Choose at most ' + slots + ' more images for this group.')
  const batches: File[][] = []
  let bytes = 0
  for (const file of accepted) {
    if (!file.size || file.size > budget)
      throw Error(file.name + ' is empty or larger than 3.75 MiB. Choose a smaller, valid image.')
    if (!batches.length || bytes + file.size > budget || batches.at(-1)!.length >= 16) {
      batches.push([])
      bytes = 0
    }
    batches.at(-1)!.push(file)
    bytes += file.size
  }
  return { batches, count: accepted.length, skipped: files.length - accepted.length }
}

export function plannedSplit(items: DatasetItem[], frozen: boolean) {
  const normal = items.filter((i) => i.kind === 'normal').length
  const explicit = items.filter((i) => i.kind === 'validation').length
  const defects = items.filter((i) => i.kind === 'defect').length
  const train = frozen
    ? items.filter((i) => i.split === 'train').length
    : normal - (explicit ? 0 : Math.ceil(normal / 5))
  const validation = items.length - train - defects
  const blocked =
    normal < 8
      ? 'Add at least 8 normal images to freeze this dataset.'
      : explicit === 1
        ? 'Add one more validation normal or remove the single image to use the automatic split.'
        : ''
  return { train, validation, defects, explicit, blocked }
}
