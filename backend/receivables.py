"""Allocate credits to targeted charges, then by service date and posting order."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from backend.models import BillingEntry


@dataclass
class ChargeAllocation:
    entry: BillingEntry
    due: int
    applied: Counter = field(default_factory=Counter)

    def apply(self, credits):
        for kind, available in credits.items():
            if self.due == 0:
                break
            applied = min(self.due, available)
            self.due -= applied
            credits[kind] -= applied
            self.applied[kind] += applied


def allocate_charges(entries):
    reversed_ids = {entry.reversal_of for entry in entries if entry.reversal_of is not None}
    charges = []
    targeted, general = defaultdict(Counter), defaultdict(Counter)
    for entry in entries:
        if entry.id in reversed_ids or entry.reversal_of is not None:
            continue
        if entry.kind == "charge":
            charges.append(ChargeAllocation(entry, entry.amount_cents))
        elif entry.target_charge_id is not None:
            targeted[entry.target_charge_id][entry.kind] += entry.amount_cents
        else:
            general[entry.service_on][entry.kind] += entry.amount_cents

    for charge in charges:
        charge.apply(targeted[charge.entry.id])
        charge.apply(general[charge.entry.service_on])
    remaining = Counter()
    for group in (general, targeted):
        for credits in group.values():
            remaining.update(credits)
    for charge in charges:
        charge.apply(remaining)
    return charges, sum(remaining.values())


def open_charges(entries):
    charges, credit = allocate_charges(entries)
    return {charge.entry.id: (charge.entry, charge.due) for charge in charges if charge.due}, credit
