"""Staff Portal (the Staff area's entry point).

  1. View flights: the portal lists the airline's flights. By default it shows
     the next 30 days; the filter form can show current/future/past flights by
     date range, source and destination.

Other staff features live in their own files:
  flight_management.py  flight customers, change status (create flights later)
  airplane.py           add airplane
  airport.py            add airport
  reports.py            flight ratings (frequent customers, reports, revenue later)
"""
from datetime import date, datetime, timedelta
from flask import Blueprint, flash, render_template, request, session

from .auth import staff_required
from ..sql import query
from ..validation import parse_date

bp = Blueprint("staff", __name__, url_prefix="/staff")


@bp.route("/")
@staff_required
def home():
    # Only this staff member's airline, taken from the session, never the form.
    airline = session["airline_name"]

    date_from_text = request.args.get("date_from", "").strip()
    date_to_text = request.args.get("date_to", "").strip()
    source = request.args.get("source", "").strip()
    destination = request.args.get("destination", "").strip()

    date_from = parse_date(date_from_text)
    date_to = parse_date(date_to_text)

    # Bad dates: warn and fall back to the default view.
    if (date_from_text and date_from is None) or (date_to_text and date_to is None):
        flash("Please enter valid dates.", "error")
        date_from = date_to = None
        date_from_text = date_to_text = ""
    elif date_from and date_to and date_from > date_to:
        flash("The start date must be on or before the end date.", "error")
        date_from = date_to = None
        date_from_text = date_to_text = ""

    filtered = bool(date_from or date_to or source or destination)

    if not filtered:
        now = datetime.now()
        flights = query(
            """SELECT Flight.*, dep.city AS dep_city, arr.city AS arr_city
              FROM Flight
              JOIN Airport AS dep ON Flight.dep_airport = dep.name
              JOIN Airport AS arr ON Flight.arr_airport = arr.name
              WHERE Flight.airline_name = %s
                AND Flight.dep_datetime >= %s
                AND Flight.dep_datetime <= %s
              ORDER BY Flight.dep_datetime""",
            (airline, now, now + timedelta(days=30)),
        )
    else:
        flights = query(
                """SELECT Flight.flight_number, Flight.dep_datetime, Flight.arr_datetime,
                        Flight.dep_airport, dep.city AS dep_city,
                        Flight.arr_airport, arr.city AS arr_city,
                        Flight.status
                FROM Flight
                JOIN Airport AS dep ON Flight.dep_airport = dep.name
                JOIN Airport AS arr ON Flight.arr_airport = arr.name
                WHERE Flight.airline_name = %s
                  AND (%s IS NULL OR DATE(Flight.dep_datetime) >= %s)
                  AND (%s IS NULL OR DATE(Flight.dep_datetime) <= %s)
                  AND (Flight.dep_airport LIKE %s OR dep.city LIKE %s)
                  AND (Flight.arr_airport LIKE %s OR arr.city LIKE %s)
                ORDER BY Flight.dep_datetime""",
                (airline,
                  date_from, date_from,
                  date_to, date_to,
                  f"%{source}%", f"%{source}%",
                  f"%{destination}%", f"%{destination}%"),
                one=False,
            )
    return render_template(
        "staff/home.html",
        airline=airline,
        flights=flights,
        filtered=filtered,
        date_from=date_from_text,
        date_to=date_to_text,
        source=source,
        destination=destination,
        today=date.today(),
        thirty_days=date.today() + timedelta(days=30),
    )
