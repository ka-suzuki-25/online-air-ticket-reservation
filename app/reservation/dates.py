"""Shared date helpers for reports (customer spending, staff sales reports).

Python's timedelta only counts days, so "one year ago", "one month ago" and
"every month in a range" are worked out here.
"""
from datetime import date, timedelta


def subtract_one_year(value):
    """Return the same calendar date one year earlier."""

    try:
        return value.replace(year=value.year - 1)
    except ValueError:
        # Handles February 29 when the previous year is not a leap year.
        return value.replace(
            year=value.year - 1,
            day=28
        )


def subtract_one_month(value):
    """Return the same calendar date one month earlier, or the last day of
    that month when it is shorter (e.g. 31 March -> 28 February)."""

    if value.month == 1:
        year, month = value.year - 1, 12
    else:
        year, month = value.year, value.month - 1

    # The last day of that month is the day before the 1st of the next one.
    last_day = (value.replace(day=1) - timedelta(days=1)).day
    return date(year, month, min(value.day, last_day))


def month_starts_between(start_date, end_date):
    """Return the first day of every month in the selected range."""

    current = start_date.replace(day=1)
    final = end_date.replace(day=1)

    months = []

    while current <= final:
        months.append(current)

        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)

    return months
