import type { PatientAppointment } from './types'

export function appointmentNoteAction(appointment: PatientAppointment): string {
  if (appointment.visit_note_id === null) return 'Start visit note'
  return appointment.visit_note_status === 'signed' ? 'View signed note' : 'Resume draft'
}
