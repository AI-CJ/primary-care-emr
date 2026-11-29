import { useState } from 'react'
import { money } from '../billingData'
import { formatPortalDate } from '../portalAppointments'

type Entry = { type: string; service_on: string; change_cents: number; description: string }

export default function VisitCosts({entries}: {entries: Entry[]}) {
  const [choice, setChoice] = useState('')
  if (!entries.length) return null
  const dates = [...new Set(entries.map(e => e.service_on))].sort().reverse()
  const day = dates.includes(choice) ? choice : dates[0]
  const lines = entries.filter(row => row.service_on === day)
  const total = (kind: string) => lines.filter(row => row.type.startsWith(kind)).reduce((sum, r) => sum + r.change_cents, 0)
  const billed = total('Charge')
  const net = lines.reduce((sum, r) => sum + r.change_cents, 0)
  const parts = [
    {key: 'payer', label: 'Insurance paid', cents: -total('Insurance payment')},
    {key: 'credit', label: 'Discounts and assistance', cents: -total('Adjustment') - total('Financial assistance')},
    {key: 'payment', label: 'You paid', cents: -total('Patient payment')},
    {key: 'due', label: net < 0 ? 'Credit on this service date' : 'Remaining for this date', cents: Math.abs(net)},
  ]
  const description = lines.find(row => row.type === 'Charge')?.description
  return <section className="visit-costs" aria-label="Cost breakdown by service date">
    <div className="visit-cost-heading"><h3>Where your payments went</h3>
      <label>Service date<select value={day} onChange={e => setChoice(e.target.value)}>{dates.map(value =>
        <option value={value} key={value}>{formatPortalDate(value)}</option>)}</select></label></div>
    {description && <p>{description}</p>}
    <div className="visit-cost-ruler"><span>Charges for this date</span><b>{money(billed)}</b></div>
    <div className="visit-cost-band" aria-hidden="true">{parts.filter(v => v.cents > 0).map(v =>
      <i data-kind={v.key} key={v.key} style={{flexGrow:v.cents}}/>)}</div>
    <ul>{parts.map(v => <li key={v.key}><i aria-hidden="true" data-kind={v.key}/><span>{v.label}</span><b>{money(v.cents || 0)}</b></li>)}</ul>
  </section>
}
