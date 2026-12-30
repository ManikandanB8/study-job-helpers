/** Call the back end. Throws an Error whose message is safe to show. */
export async function api<T>(path: string, options: { method?: string; json?: unknown; form?: FormData } = {}): Promise<T> {
  const { json, form } = options
  const res = await fetch(path, {
    method: options.method ?? (json !== undefined || form ? 'POST' : 'GET'),
    headers: json !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: form ?? (json !== undefined ? JSON.stringify(json) : undefined),
  })
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = data?.detail
    throw new Error(typeof detail === 'string' ? detail : `Something went wrong (${res.status}). Please try again.`)
  }
  return data as T
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Please try again.')
