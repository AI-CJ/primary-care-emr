import type { PlanSource } from './components/PortalCarePlan'
import type { SectionOption } from './components/SectionNavigation'

export type PortalSection = 'home' | 'messages' | 'billing' | 'documents' | 'health' | 'immunizations' | 'visits' | 'results' | 'care' | 'preferences'

export type ReportContext = { orderId: number; name: string; reportedAt: string }
export type MessageLocation = { thread: number | null; composing: boolean; report?: ReportContext; subject?: string }
type PortalLocation = { section: PortalSection; messages: MessageLocation; visitsOffset?: number; referralsOffset?: number; source?: PlanSource; reportId?: number }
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
