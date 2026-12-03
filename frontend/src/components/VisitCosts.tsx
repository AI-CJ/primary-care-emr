import { useState } from 'react'
import { money } from '../billingData'
import { formatPortalDate } from '../portalAppointments'

export type ChargeCost = {
  id: number
  service_on: string
  description: string
  billed_cents: number
  due_cents: number
  applied: Partial<Record<'insurance' | 'payment' | 'adjustment' | 'assistance', number>>
}

export default function VisitCosts({charges, unapplied}: {charges: ChargeCost[]; unapplied: number}) {
  const [selected, setSelected] = useState<number | null>(null)
  const ordered = [...charges].sort((a, b) => b.service_on.localeCompare(a.service_on) || b.id - a.id)
  const charge = ordered.find(item => item.id === selected) ?? ordered[0]
  if (!charge && !unapplied) return null

  const applied = charge?.applied ?? {}
  const parts = [
    {key: 'payer', label: 'Insurance paid', cents: applied.insurance ?? 0},
    {key: 'credit', label: 'Discounts and assistance', cents: (applied.adjustment ?? 0) + (applied.assistance ?? 0)},
    {key: 'payment', label: 'Patient payments applied', cents: applied.payment ?? 0},
    {key: 'due', label: 'Remaining on this charge', cents: charge?.due_cents ?? 0},
  ]
  return <section className="visit-costs" aria-label="Cost breakdown by charge">
    <div className="visit-cost-heading"><h3>Where your payments went</h3>
      {charge && <label>Charge by service date
        <select value={charge.id} onChange={event => setSelected(Number(event.target.value))}>
          {ordered.map(item => <option key={item.id} value={item.id}>
            {formatPortalDate(item.service_on)} · {item.description} (#{item.id})
          </option>)}
        </select>
      </label>}
    </div>
    {charge && <>
      <div className="visit-cost-ruler"><span>Charge amount</span><b>{money(charge.billed_cents)}</b></div>
      <div className="visit-cost-band" aria-hidden="true">{parts.filter(part => part.cents > 0).map(part =>
        <i data-kind={part.key} key={part.key} style={{flexGrow: part.cents}}/>)}</div>
      <ul>{parts.map(part => <li key={part.key}><i aria-hidden="true" data-kind={part.key}/>
        <span>{part.label}</span><b>{money(part.cents)}</b></li>)}</ul>
    </>}
    {unapplied > 0 && <p>Unapplied account credit: {money(unapplied)}</p>}
  </section>
}
