"""Shared chart-number and name matching for patient selection."""
from sqlalchemy import func, or_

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
