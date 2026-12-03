import { useRef } from 'react'
import { useResource } from './useResource'

const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
export const money = (cents: number) => currency.format(cents / 100)

export function useBillingRead<T>(path: string, revision: number, active = true) {
  return useResource<T>(path, revision, 'Billing could not be loaded.', active)
}

// Preserve the reference for an identical retry if the server committed before the response was lost.
export function usePostingReference() {
  const last = useRef({ body: '', reference: '' })
  return (body: object) => {
    const value = JSON.stringify(body)
    if (value !== last.current.body) last.current = { body: value, reference: crypto.randomUUID() }
    return last.current.reference
  }
}

