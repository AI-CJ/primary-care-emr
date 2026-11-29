"""Resolve targeted credits first, then match historical credits by service date and age."""
from collections import defaultdict


def open_charges(entries):
    reversed_ids = {row.reversal_of for row in entries if row.reversal_of is not None}
    charges = {}
    targeted, general = defaultdict(int), defaultdict(int)
    for row in entries:
        if row.id in reversed_ids or row.reversal_of is not None:
            continue
        if row.kind == "charge":
            charges[row.id] = [row, row.amount_cents]
        elif row.target_charge_id is not None:
            targeted[row.target_charge_id] += row.amount_cents
        else:
            general[row.service_on] += row.amount_cents
    for cid, pair in charges.items():
        row, amount = pair
        applied = min(amount, targeted[cid])
        targeted[cid] -= applied
        amount -= applied
        applied = min(amount, general[row.service_on])
        general[row.service_on] -= applied
        pair[1] = amount - applied
    credit = sum(general.values()) + sum(targeted.values())
    for pair in charges.values():
        applied = min(pair[1], credit)
        pair[1] -= applied
        credit -= applied
    return {cid: (row, due) for cid, (row, due) in charges.items() if due}, credit
