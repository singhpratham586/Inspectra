export async function api<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const multipart = body instanceof FormData
  const timeout = AbortSignal.timeout(['/train', '/jobs'].includes(path) ? 125000 : 30000)
  const res = await fetch('/api' + path, {
    signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
    method: body ? 'POST' : 'GET',
    cache: 'no-store',
    headers: body && !multipart ? { 'Content-Type': 'application/json' } : {},
    body: multipart ? body : body ? JSON.stringify(body) : undefined,
  }).catch((e) => {
    if (signal?.aborted) throw e
    throw Error(
      timeout.aborted
        ? 'The request timed out. Check activity before retrying.'
        : 'Connection lost. Check your network or the API server.',
    )
  })
  const data = await res.json().catch(() => null)
  if (!res.ok || !data)
    throw Error(
      typeof data?.detail === 'string'
        ? data.detail
        : 'Request failed (' + res.status + '). Check the inputs and try again.',
    )
  return data
}
