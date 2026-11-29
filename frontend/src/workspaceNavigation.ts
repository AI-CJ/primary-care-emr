export type StaffDestination = 'records' | 'messages' | 'dashboard' | 'patients' | 'schedule' | 'past' | 'requests' | 'results' | 'referrals' | 'goals' | 'followups' | 'audit' | 'billing' | 'desk' | 'checkout'

export const staffDestinationLabels: Record<StaffDestination, string> = {
  records: 'Submitted records', messages: 'Patient messages', dashboard: 'Dashboard', patients: 'Patients', schedule: 'Clinic Schedule', past: 'Past Appointments',
  requests: 'Appointment Requests', results: 'Lab results to review',
  referrals: 'Pending Referrals', goals: 'Active Care Goals', followups: 'Open Follow-ups',
  billing: 'Billing', audit: 'Audit activity', desk: 'Lab desk', checkout: 'Lab checkout',
}
