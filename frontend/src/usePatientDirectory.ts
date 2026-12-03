import { useRef, useState } from 'react'
import { API_BASE_URL, apiFetch, getApiErrorMessage } from './api'
import type { Patient } from './types'

export const directoryPageSize = 25

export function usePatientDirectory(setError: (message: string | null) => void) {
  const [search, setSearch] = useState('')
  const [isSearching, setIsSearching] = useState(true)
  const searchRequest = useRef(0)
  const directoryQuery = useRef('')

  const [patients, setPatients] =
    useState<Pick<Patient, 'id' | 'first_name' | 'last_name' | 'preferred_name' | 'date_of_birth' | 'archived_at'>[]>([])
  const [directoryPage, setDirectoryPage] = useState(0)
  const pageStart = directoryPage * directoryPageSize
  const [directoryTotal, setDirectoryTotal] = useState(0)

  async function searchPatients(query = search, page = 0) {
    setError(null)
    setIsSearching(true)
    const request = ++searchRequest.current

    try {
      const params = new URLSearchParams({ search: query, page: String(page), limit: String(directoryPageSize) })
      const response = await apiFetch(API_BASE_URL + '/patients/directory?' + params)

      if (request !== searchRequest.current) return
      if (!response.ok) {
        const message = await getApiErrorMessage(response)
        if (request === searchRequest.current) setError(message)
        return
      }

      const data: { items: typeof patients; total: number; page: number } = await response.json()

      if (request === searchRequest.current) {
        directoryQuery.current = query
        setDirectoryPage(data.page)
        setDirectoryTotal(data.total)
        setPatients(data.items)
      }
    } catch (requestError) {
      if (request !== searchRequest.current) return
      console.error(requestError)

      setError(
        'The server could not be reached. Try again.'
      )
    } finally {
      if (request === searchRequest.current) setIsSearching(false)
    }
  }

  function invalidateSearch() {
    searchRequest.current += 1
  }

  return {
    search, setSearch, patients, setPatients, directoryPage, setDirectoryPage,
    pageStart, directoryTotal, directoryQuery, isSearching, searchPatients, invalidateSearch,
  }
}
