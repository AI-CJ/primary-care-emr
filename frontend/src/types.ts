export type SexAtBirth =
  | 'female'
  | 'male'
  | 'intersex'
  | 'unknown'
  | 'prefer_not_to_answer'

export type Pronouns =
  | 'he/him'
  | 'she/her'
  | 'they/them'
  | 'other'
  | 'prefer_not_to_answer'
  | null

export type Patient = {
  id: number
  first_name: string
  preferred_name: string | null
  middle_name: string | null
  last_name: string
  suffix: string | null
  date_of_birth: string
  pronouns: Pronouns
  custom_pronouns: string | null
  sex_at_birth: SexAtBirth
  archived_at: string | null
}

export type PatientInput = Omit<Patient, 'id' | 'archived_at'>

export type ProblemStatus =
  | 'active'
  | 'resolved'

export type DiagnosisCode = { code: string; title: string }

export type DiagnosisIndication = {
  problem_id: number
  problem_name: string
  icd10_code: string | null
  icd10_release: string | null
}

export type Problem = {
  icd10_code?: string | null
  icd10_title?: string | null
  icd10_release?: string | null
  id: number
  patient_id: number
  name: string
  status: ProblemStatus
  onset_date: string | null
  resolved_date: string | null
  notes: string | null
}

export type ProblemInput = Omit<Problem, 'id' | 'patient_id' | 'icd10_title' | 'icd10_release'>

export type PortalProblemSummary = Pick<
  Problem,
  'id' | 'name' | 'status' | 'onset_date' | 'resolved_date'
>

export type MedicationStatus =
  | 'active'
  | 'completed'
  | 'discontinued'

export type Medication = {
  rxnorm_cui?: string | null
  rxnorm_release?: string | null
  rxnorm_kind?: string | null
  indications?: DiagnosisIndication[]
  id: number
  patient_id: number
  name: string
  strength: string | null
  dose: string | null
  route: string | null
  frequency: string | null
  status: MedicationStatus
  prescribed_on?: string | null
  start_date: string | null
  end_date: string | null
  instructions: string | null
}

export type MedicationInput = Omit<Medication, 'id' | 'patient_id' | 'indications' | 'rxnorm_release' | 'rxnorm_kind'> & { problem_ids?: number[] }

export type PortalMedicationSummary = Pick<
  Medication,
  | 'id'
  | 'name'
  | 'strength'
  | 'dose'
  | 'frequency'
  | 'status'
  | 'prescribed_on'
  | 'start_date'
  | 'end_date'
  | 'instructions'
>

export type AllergySeverity =
  | 'mild'
  | 'moderate'
  | 'severe'
  | 'unknown'

export type AllergyStatus =
  | 'active'
  | 'inactive'

export type Allergy = {
  id: number
  patient_id: number
  allergen: string
  reaction: string | null
  severity: AllergySeverity
  status: AllergyStatus
  onset_date: string | null
  notes: string | null
}

export type AllergyInput = Omit<Allergy, 'id' | 'patient_id'>

export type PortalAllergySummary = Pick<
  Allergy,
  'id' | 'allergen' | 'reaction' | 'severity' | 'status' | 'onset_date'
>

export type Vital = {
  id: number
  patient_id: number
  recorded_on: string
  systolic_bp: number | null
  diastolic_bp: number | null
  heart_rate: number | null
  respiratory_rate: number | null
  temperature_c: number | null
  oxygen_saturation: number | null
  height_cm: number | null
  weight_kg: number | null
  notes: string | null
}

export type VitalInput = Omit<Vital, 'id' | 'patient_id'>

export type PortalVitalSummary = Omit<Vital, 'patient_id' | 'notes'>

export type Encounter = {
  revision: number
  signer_name: string | null
  id: number
  patient_id: number
  appointment_id: number | null
  visit_date: string
  reason_for_visit: string
  subjective: string | null
  objective: string | null
  assessment: string | null
  plan: string | null
  patient_instructions: string | null
  finalized_at: string | null
}

export type PortalVisitSummary = Pick<
  Encounter,
  'id' | 'visit_date' | 'reason_for_visit' | 'patient_instructions'
>

export type EncounterProblem = {
  icd10_code_at_link?: string | null
  icd10_release_at_link?: string | null
  id: number
  encounter_id: number
  problem_id: number
  problem_name_at_link: string
  problem_status_at_link: ProblemStatus
  linked_at: string
}

export type EncounterMedication = {
  rxnorm_cui_at_link?: string | null
  rxnorm_release_at_link?: string | null
  rxnorm_kind_at_link?: string | null
  indications_at_link?: DiagnosisIndication[]
  id: number
  encounter_id: number
  medication_id: number
  name_at_link: string
  strength_at_link: string | null
  dose_at_link: string | null
  route_at_link: string | null
  frequency_at_link: string | null
  status_at_link: MedicationStatus
  prescribed_on_at_link?: string | null
  start_date_at_link: string | null
  end_date_at_link: string | null
  instructions_at_link: string | null
  linked_at: string
}

export type EncounterAllergy = {
  id: number
  encounter_id: number
  allergy_id: number
  allergen_at_link: string
  reaction_at_link: string | null
  severity_at_link: AllergySeverity
  status_at_link: AllergyStatus
  onset_date_at_link: string | null
  notes_at_link: string | null
  linked_at: string
}

export type EncounterVital = {
  id: number
  encounter_id: number
  vital_id: number
  recorded_on_at_link: string
  systolic_bp_at_link: number | null
  diastolic_bp_at_link: number | null
  heart_rate_at_link: number | null
  respiratory_rate_at_link: number | null
  temperature_c_at_link: number | null
  oxygen_saturation_at_link: number | null
  height_cm_at_link: number | null
  weight_kg_at_link: number | null
  notes_at_link: string | null
  linked_at: string
}

export type ReferralPriority = 'routine' | 'urgent'

export type Referral = {
  id: number
  encounter_id: number
  specialty: string
  reason: string
  priority: ReferralPriority
  status: 'requested' | 'cancelled' | 'completed'
  requested_at: string
  cancelled_at: string | null
  cancellation_reason: string | null
  completed_at: string | null
  seen_on: string | null
  follow_up_summary: string | null
}

export type ReferralInput = Pick<Referral, 'specialty' | 'reason' | 'priority'>

export type PatientReferral = Referral & {
  visit_date: string
}

export type PortalReferralSummary = Pick<
  PatientReferral,
  'id' | 'specialty' | 'priority' | 'status' | 'visit_date' | 'seen_on'
>

export type LabOrderPriority = 'routine' | 'urgent'

export type LabOrder = {
  specimen_collected_on?: string | null
  indications?: DiagnosisIndication[]
  id: number
  encounter_id: number
  test_name: string
  priority: LabOrderPriority
  clinical_reason: string | null
  status: 'ordered' | 'resulted' | 'cancelled'
  ordered_at: string
  due_on?: string | null
  cancelled_at: string | null
  cancellation_reason: string | null
}

export type LabOrderInput = Pick<LabOrder, 'test_name' | 'priority' | 'clinical_reason' | 'due_on'> & { problem_ids?: number[] }

export type LabResult = {
  id: number
  lab_order_id: number
  collected_on: string
  result_text: string
  reported_at: string
  released_at: string | null
}

export type PatientLabOrder = LabOrder & {
  visit_date: string
  result: LabResult | null
}

export type PortalLabResult = {
  collected_on: string
  result_text: string
  reported_at: string
}

export type PortalLabOrder = {
  specimen_collected_on?: string | null
  id: number
  test_name: string
  status: 'ordered' | 'resulted' | 'cancelled'
  ordered_at: string
  due_on?: string | null
  cancelled_at: string | null
  result: PortalLabResult | null
}

export type EncounterAddendum = {
  author_name: string | null
  id: number
  encounter_id: number
  content: string
  created_at: string
}

export type EncounterInput = Omit<
  Encounter,
  'id' | 'patient_id' | 'appointment_id' | 'finalized_at' | 'signer_name' | 'revision'
> & { appointment_id?: number | null }

export type AppointmentStatus =
  | 'scheduled'
  | 'checked_in'
  | 'completed'
  | 'cancelled'
  | 'no_show'

export type Appointment = {
  id: number
  patient_id: number
  scheduled_date: string
  start_time: string
  duration_minutes: number
  reason_for_visit: string
  status: AppointmentStatus
}

export type PatientAppointment = Appointment & {
  visit_note_status: 'draft' | 'signed' | null
  visit_note_id: number | null
}

export type PortalAppointmentSummary = Pick<
  Appointment,
  'id' | 'scheduled_date' | 'start_time' | 'reason_for_visit' | 'status'
>

export type AppointmentChangeRequest = {
  id: number
  appointment_id: number
  kind: 'cancel' | 'reschedule'
  status: 'pending' | 'reviewed'
  created_at: string
  reviewed_at: string | null
}

export type StaffAppointmentChangeRequest = AppointmentChangeRequest & {
  patient_name: string
  date_of_birth: string
  patient_id: number
}

export type AppointmentInput = Omit<Appointment, 'id' | 'patient_id'>

export type AppointmentStatusChange = {
  id: number
  appointment_id: number
  previous_status: AppointmentStatus | null
  new_status: AppointmentStatus
  changed_at: string
}


export type SchedulePatient = Pick<
  Patient,
  'id' | 'first_name' | 'preferred_name' | 'last_name' | 'date_of_birth'
>

export type ScheduleEntry = {
  appointment: Appointment
  patient: SchedulePatient
}

export type DailyScheduleEntry = {
  appointment: PatientAppointment
  patient: SchedulePatient
}

export type CareGoal = {
  id: number
  patient_id: number
  title: string
  target_date: string | null
  status: 'active' | 'completed' | 'discontinued'
  created_at: string
  completed_at: string | null
  completion_note: string | null
  discontinued_at: string | null
  discontinuation_reason: string | null
}


export type PortalCareGoalSummary = Pick<
  CareGoal,
  | 'id'
  | 'title'
  | 'target_date'
  | 'status'
  | 'created_at'
  | 'completed_at'
  | 'discontinued_at'
>

export type FollowUpTask = {
  team: 'clinical' | 'front_desk' | null
  priority: 'routine' | 'urgent'
  id: number
  patient_id: number
  care_goal_id: number | null
  title: string
  details: string | null
  due_date: string | null
  status: 'open' | 'completed' | 'cancelled'
  created_at: string
  completed_at: string | null
  completion_note: string | null
  cancelled_at: string | null
  cancellation_reason: string | null
}

export type PatientTimelineEntry = {
  kind:
    | 'outside_record'
    | 'visit'
    | 'vitals'
    | 'lab_order'
    | 'lab_result'
    | 'referral'
    | 'care_goal'
    | 'follow_up'
  record_id: number
  occurred_on: string
  title: string
  status: string
}
