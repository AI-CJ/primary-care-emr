import { useEffect, useState, type ReactNode } from 'react'
import { apiFetch, API_BASE_URL, getApiErrorMessage } from '../api'

export type HistoryPageProps = {
  patientId?: number
  focusId?: number
  offset: number
  onPage: (offset: number) => void
}

interface Props<T> {
  path: string
  noun: string
  size: number
  focusId?: number
  offset: number
  onPage: (offset: number) => void
  empty: string
  children: (row: T) => ReactNode
}

export default function PortalHistoryPage<T extends { id: number }>({
  path, noun, size, offset, onPage, empty, children, focusId,
}: Props<T>) {
  // One extra record answers whether an older page exists without a second count query.
  const url = API_BASE_URL + path + '?' + new URLSearchParams({
    offset: String(offset), limit: String(size + 1),
  })
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{ url: string; rows: T[]; error?: string } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const response = await apiFetch(url, { signal: controller.signal })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const rows: T[] = await response.json()
        if (!controller.signal.aborted) setResult({ url, rows })
      } catch (error) {
        if (!controller.signal.aborted) setResult({
          url, rows: [], error: error instanceof Error && !(error instanceof TypeError)
            ? error.message : 'Check your connection and try again.',
        })
      }
    }
    void load()
    return () => controller.abort()
  }, [url, attempt])

  useEffect(() => {
    if (focusId && result?.url === url) document.getElementById(`portal-${noun}-${focusId}`)?.focus()
  }, [focusId, noun, result, url])

  if (!result || result.url !== url) return <p role="status">Loading {noun}...</p>
  if (result.error) return <>
    <p role="alert">{result.error}</p>
    <button type="button" onClick={() => { setResult(null); setAttempt(attempt + 1) }}>Try Again</button>
  </>

  const rows = result.rows.slice(0, size)
  return <>
    {rows.length > 0 ? <>
      <p role="status">Showing {noun} {offset + 1}–{offset + rows.length}</p>
      <ul className="portal-records">{rows.map(row => <li key={row.id} id={`portal-${noun}-${row.id}`} tabIndex={-1}>{children(row)}</li>)}</ul>
    </> : <p>{offset ? 'No older records on this page.' : empty}</p>}
    {(offset > 0 || result.rows.length > size) && <nav aria-label={noun + ' history pages'}>
      <button type="button" className="secondary-action-button" disabled={!offset}
        onClick={() => onPage(Math.max(0, offset - size))}>Newer {noun}</button>
      <button type="button" className="secondary-action-button" disabled={result.rows.length <= size}
        onClick={() => onPage(offset + size)}>Older {noun}</button>
    </nav>}
  </>
}
