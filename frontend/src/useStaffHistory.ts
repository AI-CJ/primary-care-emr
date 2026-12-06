import { useLayoutEffect, useRef } from 'react'
import type { BillingDeskLocation } from './components/BillingDesk'
import type { ReturnPosition } from './staffReturnPosition'
import { useSessionHistory } from './useSessionHistory'
import type { StaffDestination } from './workspaceNavigation'

type ScreenIdentity = {
  destination: StaffDestination
  selectedPatient: { id: number } | null
  chartSection: string
  isAddingPatient: boolean
  isEditingPatient: boolean
  showPortalPreview: boolean
  billingLocation: BillingDeskLocation
  appointmentToReview: number | null
  selectedTask: number | null
  selectedSubmission: number | null
  selectedApplication: number | null
  noteToStart: { appointmentId: number } | null
  noteToReview: { id: number } | null
  returnPoint: ReturnPosition | null
}

function screenKey(saved: ScreenIdentity) {
  return JSON.stringify([saved.destination, saved.selectedPatient?.id, saved.selectedPatient && saved.chartSection,
    saved.isAddingPatient, saved.isEditingPatient, saved.showPortalPreview,
    saved.destination === 'billing' && !saved.selectedPatient ? saved.billingLocation.view : null,
    saved.billingLocation.view === 'claims' && saved.destination === 'billing' ? saved.billingLocation.open : null,
    saved.appointmentToReview, saved.selectedPatient && saved.selectedTask, saved.selectedPatient && saved.selectedSubmission, saved.selectedPatient && saved.selectedApplication,
    saved.noteToStart?.appointmentId, saved.noteToReview?.id])
}

export function useStaffHistory<T extends ScreenIdentity>(
  screen: T,
  confirmNavigation: () => boolean,
  restore: (saved: T) => void,
) {
  const returnPoint = useRef<ReturnPosition | null>(null)
  const current = screenKey(screen)
  const previous = useRef(current)
  const history = useSessionHistory(screen, confirmNavigation, saved => {
    previous.current = screenKey(saved)
    returnPoint.current = saved.returnPoint
    restore(saved)
  })

  useLayoutEffect(() => {
    const replace = current === previous.current
    if (!replace) returnPoint.current = null
    history.record({ ...screen, returnPoint: returnPoint.current }, replace)
    previous.current = current
  })

  function remember(point: ReturnPosition) {
    returnPoint.current = point
    history.record({ ...screen, returnPoint: point }, true)
  }

  return { backTo: history.backTo, remember }
}
