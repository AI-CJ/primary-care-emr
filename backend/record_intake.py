"""Store the original file separately from its searchable chart metadata."""
import base64
import binascii
import hashlib
from datetime import date
from pathlib import PurePath
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select

from backend.models import Patient, SubmittedRecord
from backend.patient_lifecycle import lock_active_patient

MAX_FILE = 5 * 1024 * 1024
MAX_ENCODED = ((MAX_FILE + 2) // 3) * 4
STATUS = {"received": "Awaiting review", "filed": "Filed in chart", "returned": "Returned for clarification"}
SIGNATURES = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=160)
    organization: str = Field(default="", max_length=160)
    service_on: date | None = None
    filename: str = Field(min_length=1, max_length=185)
    content: str = Field(min_length=1, max_length=MAX_ENCODED)
    reference: UUID


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["filed", "returned"]
    note: str = Field(default="", max_length=500)


async def read_upload(request):
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_ENCODED + 8192:
            raise HTTPException(413, "Choose a file of 5 MB or less.")
        payload.extend(chunk)
    try:
        return Upload.model_validate_json(payload)
    except ValidationError as exc:
        if any(e["loc"] == ("content",) and e["type"] == "string_too_long"
               for e in exc.errors(include_input=False)):
            raise HTTPException(413, "Choose a file of 5 MB or less.") from None
        raise HTTPException(422, "Check the record title, file, and date before submitting.") from None


def submit(session, account, data):
    filename = data.filename
    suffix = PurePath(filename).suffix.lower()
    if (suffix not in SIGNATURES or "/" in filename or "\\" in filename
            or any(not c.isprintable() for c in filename)):
        raise HTTPException(422, "Choose a PDF, PNG or JPEG file with a valid filename.")
    if data.service_on and data.service_on > date.today():
        raise HTTPException(422, "Choose today or an earlier record date.")
    try:
        content = base64.b64decode(data.content, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "The file could not be read.") from None
    if len(content) > MAX_FILE:
        raise HTTPException(413, "Choose a file of 5 MB or less.")
    if not content.startswith(SIGNATURES[suffix]):
        raise HTTPException(422, "File contents do not match the selected file type.")
    pid = account.patient_id
    lock_active_patient(session, pid)
    values = dict(digest=hashlib.sha256(content).hexdigest(), title=data.title, organization=data.organization,
                  service_on=data.service_on, filename=filename)
    existing = session.scalar(select(SubmittedRecord).where(SubmittedRecord.patient_id == pid,
                                                            SubmittedRecord.reference == str(data.reference)))
    if existing:
        if all(getattr(existing, k) == v for k, v in values.items()):
            return existing.id
        raise HTTPException(409, "This submission reference has already been used.")
    used = session.scalar(select(func.sum(SubmittedRecord.size)).where(SubmittedRecord.patient_id == pid)) or 0
    if used + len(content) > 50 * 1024 * 1024:
        raise HTTPException(413, "This demo chart has reached its 50 MB file limit.")
    row = SubmittedRecord(patient_id=pid, submitted_by=account.id, submitted_on=date.today(), reference=str(data.reference),
                          status="received", content=content, size=len(content), **values)
    session.add(row)
    session.flush()
    return row.id


def in_chart(session, pid, identifier):
    row = session.scalar(select(SubmittedRecord).where(SubmittedRecord.patient_id == pid, SubmittedRecord.id == identifier))
    if not row:
        raise HTTPException(404, "Submitted record not found.")
    return row


def file_data(session, pid, identifier):
    row = in_chart(session, pid, identifier)
    return {"filename": row.filename, "content": base64.b64encode(row.content).decode("ascii")}


def review(session, pid, identifier, data, actor):
    lock_active_patient(session, pid)
    row = in_chart(session, pid, identifier)
    if row.status != "received":
        if (row.status, row.review_note, row.reviewed_by) == (data.status, data.note, actor):
            return
        raise HTTPException(409, "This submission has already been reviewed. Refresh the chart.")
    if data.status == "returned" and not data.note:
        raise HTTPException(422, "Tell the patient what needs clarification.")
    row.status, row.review_note, row.reviewed_by, row.reviewed_on = data.status, data.note, actor, date.today()


def awaiting_review():
    return (select(SubmittedRecord).join(Patient, Patient.id == SubmittedRecord.patient_id)
            .where(SubmittedRecord.status == "received", Patient.archived_at.is_(None)))


def queue(session):
    rows = session.execute(awaiting_review().add_columns(Patient.first_name, Patient.last_name, Patient.date_of_birth)
            .order_by(SubmittedRecord.submitted_on, SubmittedRecord.id))
    return [dict(id=row.id, patient_id=row.patient_id, patient=f"{first} {last}", date_of_birth=dob, title=row.title,
                 submitted_on=row.submitted_on, organization=row.organization,
                 file_type=PurePath(row.filename).suffix.lstrip(".").upper()) for row, first, last, dob in rows]
