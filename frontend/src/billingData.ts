import { useEffect, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from './api'

const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
export const money = (cents: number) => currency.format(cents / 100)

export function useBillingRead<T>(path: string, revision: number, active = true) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    async function read() {
      try {
        const res = await apiFetch(API_BASE_URL + path, { signal: controller.signal })
        if (!res.ok) throw new Error(await getApiErrorMessage(res))
        const value = await res.json() as T
        if (!controller.signal.aborted) { setData(value); setError('') }
      } catch (err) {
        if (!controller.signal.aborted) { setData(null); setError(err instanceof Error ? err.message : 'Billing could not be loaded.') }
      }
    }
    void read()
    return () => controller.abort()
  }, [path, revision, active])
  return { data, error }
}
