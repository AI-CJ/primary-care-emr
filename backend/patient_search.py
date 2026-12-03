"""Shared chart-number and name matching for patient selection."""
from datetime import date, datetime

from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.models import Patient


def match_patients(query, search, name_columns):
    text = search.strip()
    if not text:
        return query
    digits = text.removeprefix("#")
    if digits.isascii() and digits.isdecimal():
        chart = int(digits)
        # Patient IDs use a signed 32-bit PostgreSQL integer.
        return query.where(Patient.id == chart) if 0 < chart <= 2147483647 else query.where(False)
    terms = text.lower().replace(",", " ").split()
    if not terms:
        return query.where(False)
    for term in dict.fromkeys(terms):
        query = query.where(or_(*(func.lower(column).contains(term, autoescape=True) for column in name_columns)))
    return query


class DirectoryPatient(BaseModel):
    id: int
    first_name: str
    last_name: str
    preferred_name: str | None
    date_of_birth: date
    archived_at: datetime | None


class DirectoryPage(BaseModel):
    items: list[DirectoryPatient]
    total: int
    page: int


def directory_page(session: Session, search: str, page: int, limit: int) -> DirectoryPage:
    names = (Patient.first_name, Patient.middle_name, Patient.preferred_name, Patient.last_name)
    matching = match_patients(select(
        Patient.id, Patient.first_name, Patient.last_name, Patient.preferred_name,
        Patient.date_of_birth, Patient.archived_at,
    ), search, names)
    total = session.scalar(select(func.count()).select_from(matching.subquery()))
    page = min(page, max(0, (total - 1) // limit))
    rows = session.execute(matching.order_by(
        Patient.last_name, Patient.first_name, Patient.date_of_birth, Patient.id,
    ).offset(page * limit).limit(limit)).mappings()
    return DirectoryPage(items=[DirectoryPatient.model_validate(row) for row in rows], total=total, page=page)
