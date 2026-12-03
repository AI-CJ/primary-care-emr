import type { PlanSource } from './components/PortalCarePlan'
import type { SectionOption } from './components/SectionNavigation'

export type PortalSection = 'home' | 'messages' | 'billing' | 'documents' | 'health' | 'immunizations' | 'visits' | 'results' | 'care' | 'preferences'

export type ReportContext = { orderId: number; name: string; reportedAt: string }
export type MessageLocation = { thread: number | null; composing: boolean; report?: ReportContext; subject?: string }
export type PortalLocation = { section: PortalSection; messages: MessageLocation; visitsOffset?: number; referralsOffset?: number; source?: PlanSource; reportId?: number }
export const portalHome: PortalLocation = { section: 'home', messages: { thread: null, composing: false } }

export const portalSections: SectionOption<PortalSection>[] = [
  { id: 'home', label: 'Home' },
  { id: 'messages', label: 'Messages' },
  { id: 'documents', label: 'Documents' },
  { id: 'health', label: 'My health' },
  { id: 'immunizations', label: 'Vaccinations' },
  { id: 'visits', label: 'Appointments & visits' },
  { id: 'results', label: 'Test results & referrals' },
  { id: 'care', label: 'Care plan' },
  { id: 'billing', label: 'Billing' },
  { id: 'preferences', label: 'Settings' },
]

export const portalSectionDescriptions: Record<PortalSection, string> = {
  messages: 'Read replies and contact your provider, office staff or billing.',
  documents: 'Find your records and statements, submit outside records and track their review.',
  home: 'Find your next appointment and choose what you want to do.',
  health: 'Review your health conditions, medications, allergies and recorded vital signs.',
  immunizations: 'Review your recorded vaccination history and documented dates.',
  visits: 'Review scheduled appointments, visit summaries and appointment change requests.',
  results: 'Find test results shared by the clinic, lab requests and specialist referrals.',
  care: 'Review visit instructions, shared referrals and progress on your goals.',
  billing: 'Review your balance, manage insurance and get help with visit costs.',
  preferences: 'Choose how you prefer to receive clinic updates.',
}
