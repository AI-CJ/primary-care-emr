import { useEffect, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from './api'

type ReadResult<T> = { path: string; data: T | null; error: string }

export function useResource<T>(path: string, revision: number, fallback: string, active = true, { keepDataOnError = false } = {}) {
  const [result, setResult] = useState<ReadResult<T> | null>(null)

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()

    async function read() {
      try {
        const response = await apiFetch(API_BASE_URL + path, { signal: controller.signal })
        if (!response.ok) throw new Error(await getApiErrorMessage(response))
        const data = await response.json() as T
        if (!controller.signal.aborted) setResult({ path, data, error: '' })
      } catch (error) {
        if (controller.signal.aborted) return
        const message = error instanceof Error && !(error instanceof TypeError)
          ? error.message
          : fallback
        setResult(previous => ({
          path, data: keepDataOnError && previous?.path === path ? previous.data : null, error: message,
        }))
      }
    }

    void read()
    return () => controller.abort()
  }, [path, revision, fallback, active, keepDataOnError])

  return result?.path === path ? result : { data: null, error: '' }
}
