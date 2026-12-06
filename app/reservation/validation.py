"""Shared helpers to read and check form values.

Each parse_* function turns the text from a form into a Python value, or
returns None when the text is empty or invalid, so routes can decide which
error message to show.
"""
from datetime import date, datetime


def parse_date(text):
    """Return a date from 'YYYY-MM-DD' (a date input), or None if the text
    is empty or invalid."""
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def parse_datetime(text):
    """Return a datetime from 'YYYY-MM-DDTHH:MM' (a datetime-local input),
    or None if the text is empty or invalid."""
    try:
        return datetime.fromisoformat(text) if text else None
    except ValueError:
        return None
