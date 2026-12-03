export type StaffDestination = 'records' | 'messages' | 'dashboard' | 'patients' | 'schedule' | 'past' | 'requests' | 'results' | 'referrals' | 'goals' | 'followups' | 'audit' | 'billing' | 'desk' | 'checkout'

export const staffDestinationLabels: Record<StaffDestination, string> = {
  records: 'Submitted records', messages: 'Patient messages', dashboard: 'Dashboard', patients: 'Patients', schedule: 'Clinic schedule', past: 'Past appointments',
  requests: 'Appointment requests', results: 'Lab results to review',
  referrals: 'Pending referrals', goals: 'Active care goals', followups: 'Open follow-ups',
  billing: 'Billing', audit: 'Audit activity', desk: 'Lab desk', checkout: 'Lab checkout',
}
