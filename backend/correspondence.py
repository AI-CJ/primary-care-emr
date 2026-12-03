"""Patient-owned conversations routed to the office, clinicians or billing."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from backend.medication_renewals import renewal_status
from backend.models import MedicationRenewal, Encounter, LabOrder, LabResult, Patient, PortalMessage, PortalThread, UserAccount
from backend.patient_lifecycle import lock_active_patient


class MessageBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    body: str = Field(min_length=1, max_length=4000)
    reference: UUID


class ReportReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["lab_report"]
    order_id: int = Field(gt=0)


class Compose(MessageBody):
    report: ReportReference | None = None
    recipient: Literal["office", "provider", "billing"]
    subject: str = Field(min_length=1, max_length=120)


class Reply(MessageBody):
    thread_id: int = Field(gt=0)


def staff_mailbox(role):
    recipients = {"admin": ("office", "billing"), "clinician": ("provider",)}
    return PortalThread.recipient.in_(recipients.get(role, ()))


def visible(account):
    if account.account_type == "patient":
        return PortalThread.patient_id == account.patient_id
    return staff_mailbox(account.workspace_role)


def get_thread(session, account, identifier):
    thread = session.scalar(select(PortalThread).where(visible(account), PortalThread.id == identifier))
    if thread is None:
        raise HTTPException(404, "Conversation not found.")
    return thread


def latest_messages(mailbox):
    return (select(PortalMessage.thread_id, func.max(PortalMessage.id).label("last_id"))
            .join(PortalThread).where(mailbox).group_by(PortalMessage.thread_id).subquery())


def unanswered_count(role):
    latest = latest_messages(staff_mailbox(role))
    return (select(func.count()).select_from(latest)
            .join(PortalMessage, PortalMessage.id == latest.c.last_id)
            .join(UserAccount, UserAccount.id == PortalMessage.sender_id)
            .where(UserAccount.account_type == "patient"))


def inbox(session, account):
    latest = latest_messages(visible(account))
    query = (select(PortalThread, Patient.first_name, Patient.last_name, Patient.date_of_birth, PortalMessage.sent_at, UserAccount.account_type)
             .join(latest, latest.c.thread_id == PortalThread.id).join(PortalMessage, PortalMessage.id == latest.c.last_id)
             .join(UserAccount, UserAccount.id == PortalMessage.sender_id).join(Patient, Patient.id == PortalThread.patient_id)
             .order_by(PortalMessage.sent_at.desc(), PortalMessage.id.desc()))
    return [dict(id=t.id, subject=t.subject, recipient=t.recipient, patient=f"{first} {last}", date_of_birth=dob,
                 updated_at=utc_stamp(updated), awaiting_staff=who == "patient") for t, first, last, dob, updated, who in session.execute(query)]


def utc_stamp(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def released_report(session, patient_id, order_id):
    row = session.execute(
        select(LabOrder.test_name, LabResult.reported_at, LabResult.collected_on, LabResult.result_text)
        .join(LabResult, LabResult.lab_order_id == LabOrder.id)
        .join(Encounter, Encounter.id == LabOrder.encounter_id)
        .where(LabOrder.id == order_id, Encounter.patient_id == patient_id,
               Encounter.finalized_at.is_not(None), LabResult.released_at.is_not(None))
    ).one_or_none()
    if row is None:
        return None
    return {"kind": "lab_report", "order_id": order_id, "test_name": row.test_name,
            "reported_at": utc_stamp(row.reported_at), "collected_on": row.collected_on,
            "result_text": row.result_text}


def read_messages(session, thread, account):
    rows = session.execute(select(PortalMessage, UserAccount).join(UserAccount, UserAccount.id == PortalMessage.sender_id)
                           .where(PortalMessage.thread_id == thread.id).order_by(PortalMessage.id))
    messages = []
    for message, sender in rows:
        item = dict(id=message.id, body=message.body, sent_at=utc_stamp(message.sent_at),
                    patient_sender=sender.account_type == "patient")
        if account.account_type == "staff" and sender.account_type == "staff":
            item["author"] = sender.username
        messages.append(item)
    if messages and thread.lab_order_id is not None:
        messages[0]["report"] = released_report(session, thread.patient_id, thread.lab_order_id)
    renewal = session.get(MedicationRenewal, thread.id)
    if messages and renewal:
        response = next((m["body"] for m in messages if m["id"] == renewal.review_message_id), None)
        messages[0]["renewal"] = renewal_status(renewal, response)
    return messages


def send(session, account, data):
    new = isinstance(data, Compose)
    thread = None if new else get_thread(session, account, data.thread_id)
    lock_active_patient(session, account.patient_id if new else thread.patient_id)
    existing = session.scalar(select(PortalMessage).where(PortalMessage.sender_id == account.id,
                                                           PortalMessage.reference == str(data.reference)))
    order_id = data.report.order_id if new and data.report else None
    if existing:
        original = get_thread(session, account, existing.thread_id)
        first = session.scalar(select(func.min(PortalMessage.id)).where(PortalMessage.thread_id == original.id))
        same = ((first == existing.id and original.recipient == data.recipient and original.subject == data.subject
                 and original.lab_order_id == order_id)
                if new else first != existing.id and original.id == thread.id)
        if same and existing.body == data.body:
            return original.id
        raise HTTPException(409, "This message reference has already been used.")
    if new:
        if order_id is not None:
            if data.recipient != "provider":
                raise HTTPException(422, "Report questions go to your provider.")
            if released_report(session, account.patient_id, order_id) is None:
                raise HTTPException(404, "Shared report not available.")
        thread = PortalThread(patient_id=account.patient_id, subject=data.subject,
                              recipient=data.recipient, lab_order_id=order_id)
        session.add(thread)
        session.flush()
    message = PortalMessage(thread_id=thread.id, sender_id=account.id, body=data.body,
                            reference=str(data.reference), sent_at=datetime.now(timezone.utc))
    session.add(message)
    if not new and account.account_type == "staff" and account.workspace_role == "clinician":
        renewal = session.get(MedicationRenewal, thread.id)
        if renewal and renewal.review_message_id is None:
            session.flush()
            renewal.review_message_id = message.id
    return thread.id
