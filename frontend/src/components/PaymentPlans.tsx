import { useRef, useState } from 'react'
import { money } from '../billingData'
import { localDate } from '../date'
import { formatPortalDate } from '../portalAppointments'

export type Charge = { id: number; due_cents: number; description: string; service_on: string }
export type Plan = { charge_id: number; remaining_cents: number; principal_cents: number;
  installments: { due_on: string; remaining_cents: number; amount_cents: number }[] }
export type Save = (url: string, method: string, payload: object, notice: string) => Promise<boolean>

// Preserve the reference for an identical retry if the server committed before the response was lost.
export function usePostingReference() {
  const last = useRef({ body: '', reference: '' })
  return (body: object) => {
    const value = JSON.stringify(body)
    if (value !== last.current.body) last.current = { body: value, reference: crypto.randomUUID() }
    return last.current.reference
  }
}

export function PaymentPlans({plans}: {plans: Plan[]}) {
  if (!plans.length) return null
  return <section className="billing-panel" aria-label="Installment plans"><h3>Installment plans</h3>
    {plans.map(plan => <details key={plan.charge_id}><summary>Charge #{plan.charge_id} · {plan.remaining_cents
      ? money(plan.remaining_cents) + ' remaining' : 'Paid in full'}</summary>
      <ul className="plan-schedule">{plan.installments.map((part, index) => <li key={part.due_on}>
        <span>Installment {index + 1} · {formatPortalDate(part.due_on)}</span>
        <strong>{!part.remaining_cents ? 'Paid' : (part.due_on < localDate() ? 'Past due · ' : 'Due · ') + money(part.remaining_cents)}</strong>
      </li>)}</ul></details>)}</section>
}

export function Allocate({charges, plans, base, save, busy}: {charges: Charge[]; plans: Plan[]; base: string; save: Save; busy: boolean}) {
  const [id, setId] = useState('')
  const [kind, setKind] = useState('payment')
  const reference = usePostingReference()
  const [generation, setGeneration] = useState(0)
  const charge = charges.find(row => String(row.id) === id)
  const hasPlan = plans.some(row => row.charge_id === Number(id))
  if (!charges.length) return null
  return <section className="billing-panel"><h3>Apply to an open charge</h3><form key={generation} onSubmit={async e => {
    e.preventDefault()
    if (!charge) return
    const form = new FormData(e.currentTarget)
    const plan = kind === 'plan'
    const body = plan ? { charge_id: charge.id, principal_cents: charge.due_cents, months: Number(form.get('months')), first_due: form.get('due') }
      : { target_charge_id: charge.id, service_on: charge.service_on, kind, description: form.get('description'),
        amount_cents: Math.round(Number(form.get('amount')) * 100) }
    if (await save(base + (plan ? '/plans' : '/entries'), 'POST', {...body, reference: reference({body,generation})},
      plan ? 'Installment plan created.' : 'Payment applied.')) {
      setGeneration(n => n + 1); setId(''); setKind('payment')
    }
  }}><fieldset disabled={busy}><label>Open charge<select value={id} required onChange={e => { setId(e.target.value); setKind('payment') }}>
    <option value="">Choose a charge</option>{charges.map(c => <option key={c.id} value={c.id}>
      #{c.id} · {c.description} · {formatPortalDate(c.service_on)} · {money(c.due_cents)}</option>)}</select></label>
    {charge && <><label>Action<select value={kind} onChange={e => setKind(e.target.value)}>
      <option value="payment">Patient payment</option><option value="insurance">Payer payment</option>
      {!hasPlan && <option value="plan">Set up monthly installments</option>}</select></label>
      {kind === 'plan' ? <><label>Number of installments<input type="number" name="months" defaultValue="2" min="2" max={Math.min(24,charge.due_cents)} required/></label>
        <label>First installment due<input type="date" name="due" min={localDate()} defaultValue={localDate()} required/></label></>
        : <><label>Applied amount ($)<input type="number" name="amount" min=".01" max={charge.due_cents / 100} step=".01" required/></label>
          <label>Payment description<input name="description" required maxLength={200}/></label></>}
      <button>{kind === 'plan' ? 'Create installment plan' : 'Apply payment'}</button></>}</fieldset></form></section>
}

export function Reverse({id, base, save, busy}: {id: number; base: string; save: Save; busy: boolean}) {
  const reference = usePostingReference()
  return <details><summary>Correct posting #{id}</summary><form onSubmit={async e => {
    e.preventDefault()
    const reason = String(new FormData(e.currentTarget).get('reason'))
    await save(base + '/entries/' + id + '/reversal', 'POST', {reason, reference: reference({id,reason})}, 'Reversal posted.')
  }}><fieldset disabled={busy}><label>Reason for reversal<input name="reason" maxLength={150} required/></label>
    <button>Reverse posting</button></fieldset></form></details>
}
