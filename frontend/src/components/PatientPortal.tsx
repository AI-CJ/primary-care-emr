import PatientDob from './PatientDob'
import { lazy, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import clinicWelcome from '../assets/practice-welcome.webp'
import PracticeContacts from './PracticeContacts'
import Documents from './Documents'
import SectionNavigation from './SectionNavigation'
import { useSessionHistory } from '../useSessionHistory'
import { portalHome, type PortalSection, type MessageLocation, portalSections, portalSectionDescriptions } from '../portalNavigation'
import PortalAppointments from './PortalAppointments'
import PortalHome from './PortalHome'
import PortalProblemList from './PortalProblemList'
import PortalMedications from './PortalMedications'
import PortalAllergies from './PortalAllergies'
import PortalVitals from './PortalVitals'
import PortalVisits from './PortalVisits'
import PortalCarePlan, { type PlanSource } from './PortalCarePlan'
import PortalLabResults from './PortalLabResults'
import PortalReferrals from './PortalReferrals'
import { ImagingHistory } from './ChartHistory'
import Immunizations from './Immunizations'
import PortalCommunicationPreferences from './PortalCommunicationPreferences'
import PortalAppointmentChangeRequests from './PortalAppointmentChangeRequests'
import './PatientPortalPreview.css'

const MessageCenter = lazy(() => import('./MessageCenter'))
const Billing = lazy(() => import('./Billing'))

export default function PatientPortal({ goHomeRef, displayName, dateOfBirth }: {
  displayName?: string | null
  dateOfBirth?: string | null
  goHomeRef: RefObject<(() => void) | null>
}) {
  const scope = useRef<HTMLElement>(null)
  function mayLeaveMessage() {
    const form = scope.current?.querySelector<HTMLFormElement>('.correspondence-form[data-unsaved="true"]')
    return !form || !form.getClientRects().length || window.confirm('Discard this message draft?')
  }
  const history = useSessionHistory(portalHome, mayLeaveMessage)
  const { section, messages } = history.route
  const [visited, setVisited] = useState<PortalSection[]>(['home'])
  const pageHeading = useRef<HTMLHeadingElement>(null)
  const sectionHeading = useRef<HTMLHeadingElement>(null)
  const previousSection = useRef(section)

  useEffect(() => {
    if (previousSection.current === section) return
    previousSection.current = section
    const heading = section === 'home' ? pageHeading.current : sectionHeading.current
    heading?.focus()
  }, [section])

  function navigate(next: PortalSection) {
    if (next === section) return
    if (section === 'messages' && !mayLeaveMessage()) return
    history.navigate({ ...history.route, section: next, source: undefined, reportId: undefined, messages: section === 'messages' ? portalHome.messages : messages })
    setVisited((current) => current.includes(next) ? current : [...current, next])
  }

  function openMessage(messages: MessageLocation) {
    history.navigate({ ...history.route, section: 'messages', messages })
    setVisited(current => current.includes('messages') ? current : [...current, 'messages'])
  }

  function openReport(reportId?: number) {
    history.navigate({ ...history.route, section: 'results', source: undefined, reportId })
  }

  function openSource(source: PlanSource) {
    const visits = source.kind === 'visit'
    const destination = visits ? 'visits' : 'results'
    const size = visits ? 5 : 3
    history.record({ ...history.route, source }, true)
    history.navigate({ ...history.route, section: destination, source, reportId: undefined,
      [visits ? 'visitsOffset' : 'referralsOffset']: Math.floor(source.index / size) * size })
    setVisited(current => current.includes(destination) ? current : [...current, destination])
  }

  useLayoutEffect(() => {
    goHomeRef.current = () => {
      if (section === 'home') pageHeading.current?.focus()
      else navigate('home')
    }
    return () => { goHomeRef.current = null }
  })
  const navigation = <SectionNavigation label="Patient portal sections" compactLabel="Portal section" options={portalSections} current={section} onChange={navigate} />

  return (
    <main ref={scope} className="portal-preview patient-workspace">
      <div className={section === 'home' ? 'portal-shell' : 'portal-shell portal-reading-room'}>
        <header className={section === 'home' ? 'portal-header portal-welcome' : 'portal-header'}>
          <div>{section !== 'billing' && <p className="portal-eyebrow">{displayName ? <>{displayName} · <PatientDob value={dateOfBirth} /></> : 'Primary care'}</p>}
          <h1 ref={pageHeading} tabIndex={-1}>{section === 'health' ? 'My health summary' : 'Your patient portal'}</h1></div>
          {section === 'home' && <img className="portal-welcome-photo" src={clinicWelcome} alt="" />}
        </header>
        {section !== 'home' && navigation}
        <div className="portal-reading-content">
        {section !== 'home' && <div className="portal-section-heading">
          <h2 ref={sectionHeading} tabIndex={-1}>{portalSections.find((item) => item.id === section)?.label}</h2>
          <p>{portalSectionDescriptions[section]}</p>
        </div>}
        {section === 'home' && <><PortalHome onNavigate={navigate} onReport={openReport} /><PracticeContacts /></>}
        {section === 'health' && <div className="portal-grid">
          <PortalProblemList />
          <PortalMedications onThread={thread => openMessage({ thread, composing: false })}
            onQuestion={subject => openMessage({ thread: null, composing: true, subject })} />
          <PortalAllergies />
          <PortalVitals />
        </div>}
        {visited.includes('visits') && <div className="portal-grid portal-visits-grid" hidden={section !== 'visits'}>
          {section === 'visits' && <PortalAppointments />}
          <PortalAppointmentChangeRequests />
          {section === 'visits' && <PortalVisits focusId={history.route.source?.kind === 'visit' ? history.route.source.id : undefined} offset={history.route.visitsOffset ?? 0}
            onPage={offset => history.navigate({ ...history.route, source: undefined, visitsOffset: offset })} />}
        </div>}
        {section === 'results' && <div className="portal-grid portal-results-grid">
          <PortalLabResults reportId={history.route.reportId} onList={() => openReport()} onAsk={report => openMessage({ thread: null, composing: true, report })} />
          <PortalReferrals focusId={history.route.source?.kind === 'referral' ? history.route.source.id : undefined} offset={history.route.referralsOffset ?? 0}
            onPage={offset => history.navigate({ ...history.route, source: undefined, referralsOffset: offset })} />
          <ImagingHistory />
        </div>}
        {visited.includes('billing') && <div hidden={section !== 'billing'}><Billing active={section === 'billing'} /><PracticeContacts /></div>}
        {visited.includes('messages') && <div hidden={section !== 'messages'}><MessageCenter active={section === 'messages'} location={messages}
          onNavigate={(next, replace) => history.navigate({ ...history.route, section: 'messages', messages: next }, replace)}/></div>}
        {visited.includes('documents') && <div hidden={section !== 'documents'}>
          <Documents active={section === 'documents'} />
        </div>}
        {section === 'immunizations' && <div className="portal-grid"><Immunizations /></div>}
        {section === 'care' && <div className="portal-grid">
          <PortalCarePlan onSource={openSource} returnSource={history.route.source} />
        </div>}
        {visited.includes('preferences') && <div className="portal-grid" hidden={section !== 'preferences'}>
          <PortalCommunicationPreferences />
        </div>}
        </div>
      </div>
    </main>
  )
}
