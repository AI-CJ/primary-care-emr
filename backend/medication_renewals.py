"""Route patient renewal requests to clinicians and retain the response in the conversation."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Medication, MedicationRenewal, PortalMessage, PortalThread, RenewalAttempt, UserAccount
from backend.patient_lifecycle import lock_active_patient


class RequestRenewal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    medication_id: int = Field(gt=0)
    reference: UUID


def request_renewal(session: Session, account: UserAccount, data: RequestRenewal) -> int:
    lock_active_patient(session, account.patient_id)
    attempt = session.get(RenewalAttempt, (account.id, str(data.reference)))
    if attempt is not None:
        renewal = session.get(MedicationRenewal, attempt.thread_id)
        if renewal.medication_id != data.medication_id:
            raise HTTPException(409, "This request reference has already been used.")
        return attempt.thread_id

    medication = session.scalar(select(Medication).where(
        Medication.id == data.medication_id, Medication.patient_id == account.patient_id,
    ).with_for_update())
    if medication is None:
        raise HTTPException(404, "Medication not found.")
    if medication.status != "active":
        raise HTTPException(409, "Only an active medication can be requested for renewal.")
    renewal = session.scalar(select(MedicationRenewal).where(
        MedicationRenewal.medication_id == medication.id, MedicationRenewal.review_message_id.is_(None),
    ))
    if renewal is None:
        label = " · ".join(part for part in (medication.name, medication.strength) if part)
        thread = PortalThread(patient_id=account.patient_id, recipient="provider", subject=("Renewal request: " + label)[:120])
        session.add(thread)
        session.flush()
        renewal = MedicationRenewal(thread_id=thread.id, medication_id=medication.id, medication_label=label)
        session.add(renewal)
        session.add(PortalMessage(thread_id=thread.id, sender_id=account.id, reference=str(uuid4()),
                                  sent_at=datetime.now(timezone.utc), body=f"Please review my request to renew {label}."))
        session.flush()
    session.add(RenewalAttempt(account_id=account.id, reference=str(data.reference), thread_id=renewal.thread_id))
    return renewal.thread_id


def renewal_status(renewal: MedicationRenewal, response: str | None) -> dict:
    return {"thread_id": renewal.thread_id, "medication_id": renewal.medication_id,
            "medication": renewal.medication_label,
            "status": "reviewed" if renewal.review_message_id is not None else "awaiting_review",
            "response": response}


def list_renewals(session: Session, patient_id: int) -> list[dict]:
    rows = session.execute(
        select(MedicationRenewal, PortalMessage.body)
        .join(PortalThread, PortalThread.id == MedicationRenewal.thread_id)
        .outerjoin(PortalMessage, PortalMessage.id == MedicationRenewal.review_message_id)
        .where(PortalThread.patient_id == patient_id)
        .order_by(MedicationRenewal.thread_id.desc())
    )
    return [renewal_status(renewal, body) for renewal, body in rows]
