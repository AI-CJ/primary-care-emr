export type StaffDestination = 'dashboard' | 'patients' | 'schedule' | 'past' | 'requests' | 'labs' | 'results' | 'referrals' | 'goals' | 'followups' | 'audit' | 'desk' | 'checkout'

export const staffDestinationLabels: Record<StaffDestination, string> = {
  dashboard: 'Dashboard', patients: 'Patients', schedule: 'Clinic Schedule', past: 'Past Appointments',
  requests: 'Appointment Requests', labs: 'Lab order tracking', results: 'Lab results to review',
  referrals: 'Pending Referrals', goals: 'Active Care Goals', followups: 'Open Follow-ups',
  audit: 'Audit activity', desk: 'Lab desk', checkout: 'Lab checkout',
}
