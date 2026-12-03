export const noteFields = {
  visit_date: 'Visit date',
  reason_for_visit: 'Reason for visit',
  subjective: 'Subjective',
  objective: 'Objective',
  assessment: 'Assessment',
  plan: 'Plan',
  patient_instructions: 'Patient instructions',
}
type NoteField = keyof typeof noteFields
export const fieldNames = Object.keys(noteFields) as NoteField[]
