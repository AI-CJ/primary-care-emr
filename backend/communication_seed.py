"""Fictional correspondence for the two interactive patient accounts."""
import hashlib
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from backend.models import PortalThread, PortalMessage, SubmittedRecord, UserAccount


def seed_communications(session, today):
    accounts = {a.username: a for a in session.scalars(select(UserAccount))}
    def thread(owner, destination, subject, days_ago, messages):
        t = PortalThread(patient_id=accounts[owner].patient_id, recipient=destination, subject=subject)
        session.add(t)
        session.flush()
        start = datetime.combine(today - timedelta(days=days_ago), time(14, 10), timezone.utc)
        for index, (author, body) in enumerate(messages):
            session.add(PortalMessage(thread_id=t.id, sender_id=accounts[author].id, reference=str(uuid4()),
                                      sent_at=start + timedelta(hours=2 * index), body=body))

    thread("jordan.lee", "provider", "Home readings for my follow-up", 3, [
        ("jordan.lee", "I've kept my home blood pressure readings in a notebook. Would that be useful at my next visit?"),
        ("clinician", "Yes. Please bring your notebook and your home cuff so we can review them together.")])
    thread("jordan.lee", "office", "Copy of my prior therapy summary", 1, [
        ("jordan.lee", "I found my old hand therapy discharge summary and submitted the file under Documents. Can you confirm you received it?")])
    thread("maria.thompson", "billing", "Itemized receipt for an office visit", 2, [
        ("maria.thompson", "Where can I find an itemized receipt for the payment I made at my last office visit?")])
    file = (Path(__file__).with_name("data") / "demo-therapy-summary.pdf").read_bytes()
    owner = accounts["jordan.lee"]
    session.add(SubmittedRecord(patient_id=owner.patient_id, submitted_by=owner.id, submitted_on=today - timedelta(days=1),
        title="Hand therapy discharge summary", organization="Piedmont Hand Therapy", reference=str(uuid4()),
        filename="therapy-discharge-summary.pdf", content=file, size=len(file), digest=hashlib.sha256(file).hexdigest(), status="received"))
