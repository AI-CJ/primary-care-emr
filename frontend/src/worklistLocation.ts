import { createContext, useContext, type Dispatch, type SetStateAction } from 'react'

export type WorklistLocation = { query: string; page: number; filter: string }
export const initialWorklist: WorklistLocation = { query: '', page: 0, filter: 'all' }
export const WorklistLocationContext = createContext<{
  location: WorklistLocation
  update: Dispatch<SetStateAction<WorklistLocation>>
} | null>(null)

export function useWorklistLocation() {
  const state = useContext(WorklistLocationContext)
  if (!state) throw new Error('A worklist needs an active staff workspace.')
  return state
}
