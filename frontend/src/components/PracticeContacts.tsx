import { WorkspaceIcon } from './WorkspaceIcon'
import './Communication.css'

const contacts = [
  { name: 'Office and administration', icon: 'patients', phone: '(828) 555-0142', dial: '+18285550142', email: 'admin@primarycare.example' },
  { name: 'Billing office', icon: 'billing', phone: '(828) 555-0168', dial: '+18285550168', email: 'billing@primarycare.example' },
] as const

export default function PracticeContacts() {
  return <section className="practice-contacts" aria-label="Practice contact information">
    <header><h3>Contact the practice</h3><small>Fictional demo contacts</small></header>
    <div>{contacts.map(c => <section key={c.dial}>
      <h4><WorkspaceIcon name={c.icon} size={18}/>{c.name}</h4>
      <a href={'tel:' + c.dial}>{c.phone}</a><a href={'mailto:' + c.email}>{c.email}</a>
    </section>)}</div>
  </section>
}
