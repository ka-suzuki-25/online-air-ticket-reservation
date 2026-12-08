"""Staff: manage their airline's flights.

  1. View flights: customers of one flight (the flight list is on the
     Staff Portal, staff.py)
  2. Create new flights
  3. Change status of flights
"""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    session,
    request
)

from .auth import staff_required
from ..sql import execute, query
from ..validation import parse_datetime

bp = Blueprint("flight_management", __name__, url_prefix="/staff/flights")

ALLOWED_STATUS = ("on time", "delayed", "canceled")


@bp.route("/customers")
@staff_required
def flight_customers():
    """All customers who hold a ticket for one flight of this airline."""
    airline = session["airline_name"]
    flight_number = request.args.get("flight_number", "").strip()
    dep_datetime = request.args.get("dep_datetime", "").strip()

    if not flight_number or not dep_datetime:
        flash("Choose a flight to see its customers.", "error")
        return redirect(url_for("staff.home"))

    flight = query(
        """SELECT flight_number, dep_datetime, arr_datetime, dep_airport,
                  arr_airport, status
           FROM Flight
          WHERE airline_name = %s AND flight_number = %s AND dep_datetime = %s""",
        (airline, flight_number, dep_datetime),
        one=True
    )

    if flight is None:
        flash("That flight was not found for %s." % airline, "error")
        return redirect(url_for("staff.home"))

    customers = query(
        """SELECT Ticket.ticket_id, Customer.name, Customer.email, Ticket.sold_price, Ticket.purchase_datetime
           FROM Ticket
           JOIN Customer ON Ticket.customer_email = Customer.email
          WHERE Ticket.airline_name = %s AND Ticket.flight_number = %s AND Ticket.dep_datetime = %s
          ORDER BY Customer.name""",
        (airline, flight_number, dep_datetime)
    )

    return render_template(
        "flight_management/flight_customers.html",
        airline=airline,
        flight=flight,
        customers=customers,
    )


@bp.route("/new", methods=("GET", "POST"))
@staff_required
def create_flight():
    """Create a new flight for this staff member's airline."""
    airline = session["airline_name"]
    airports = query(
                "SELECT name, city FROM Airport ORDER BY name",
            )
    airplanes = query(
                "SELECT airplane_id, manufacturer, num_seats FROM Airplane WHERE airline_name = %s ORDER BY airplane_id",
                (airline,)
            )

    if request.method == "POST":
        flight_number = request.form.get("flight_number", "").strip()
        dep_airport = request.form.get("dep_airport", "").strip()
        arr_airport = request.form.get("arr_airport", "").strip()
        dep_text = request.form.get("dep_datetime", "").strip()
        arr_text = request.form.get("arr_datetime", "").strip()
        airplane_id = request.form.get("airplane_id", "").strip()
        price_text = request.form.get("base_price", "").strip()
        status = request.form.get("status", "").strip()

        dep_datetime = parse_datetime(dep_text)
        arr_datetime = parse_datetime(arr_text)
        try:
            base_price = Decimal(price_text)
        except InvalidOperation:
            base_price = None

        # The dropdown lists above say which values are allowed, so a
        # changed form cannot pick another airline's airplane.
        airport_names = {a["name"] for a in airports}
        airplane_ids = {p["airplane_id"] for p in airplanes}

        error = None
        if not all([flight_number, dep_airport, arr_airport, dep_text,
                    arr_text, airplane_id, price_text, status]):
            error = "Please fill in all fields."
        elif len(flight_number) > 30:
            error = "Flight number is too long (30 characters at most)."
        elif dep_airport not in airport_names or arr_airport not in airport_names:
            error = "Choose airports from the list."
        elif dep_airport == arr_airport:
            error = "Departure and arrival airports must be different."
        elif dep_datetime is None or arr_datetime is None:
            error = "Please enter valid departure and arrival times."
        elif dep_datetime <= datetime.now():
            error = "The departure time must be in the future."
        elif arr_datetime <= dep_datetime:
            error = "The arrival time must be after the departure time."
        elif airplane_id not in airplane_ids:
            error = "Choose one of %s's airplanes." % airline
        elif base_price is None or base_price < 0:
            error = "Base price must be a number of 0 or more."
        elif status not in ALLOWED_STATUS:
            error = "Choose a valid status."
        else:
            existing = query(
                "SELECT * FROM Flight WHERE airline_name = %s AND flight_number = %s AND dep_datetime = %s",
                (airline, flight_number, dep_datetime),
                one=True,
            )
            if existing:
                error = "Flight %s departing %s already exists." % (
                    flight_number, dep_datetime.strftime("%Y-%m-%d %H:%M"))

        if error is None:
            execute(
                """
                INSERT INTO Flight (airline_name, flight_number, dep_airport, dep_datetime,
                                    arr_airport, arr_datetime, airplane_id, status, base_price)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (airline, flight_number, dep_airport, dep_datetime,
                 arr_airport, arr_datetime, airplane_id, status, base_price)
            )
            flash("Flight %s departing %s was created." % (
                flight_number, dep_datetime.strftime("%Y-%m-%d %H:%M")), "success")
            return redirect(url_for("flight_management.create_flight"))

        flash(error, "error")

    return render_template(
        "flight_management/create_flight.html",
        airline=airline,
        airports=airports,
        airplanes=airplanes,
        statuses=ALLOWED_STATUS,
    )


@bp.route("/change-status", methods=("GET", "POST"))
@staff_required
def change_status():
    airline = session["airline_name"]

    if request.method == "POST":
        flight_number = (request.form.get("flight_number") or "").strip()
        dep_datetime = (request.form.get("dep_datetime") or "").strip()
        new_status = (request.form.get("status") or "").strip()

        if new_status not in ALLOWED_STATUS:
            flash("Choose a valid status.", "error")
        else:
            # the airline comes from the session, never from the form, so a
            # member of staff cannot edit another airline's flight
            changed = execute(
                """
                UPDATE Flight
                   SET status = %s
                 WHERE airline_name  = %s
                   AND flight_number = %s
                   AND dep_datetime  = %s
                """,
                (new_status, airline, flight_number, dep_datetime))
            if changed:
                flash("Flight %s departing %s is now %s."
                      % (flight_number, dep_datetime, new_status), "success")
            else:
                flash("No flight of %s matched that flight number and "
                      "departure time." % airline, "error")
        return redirect(url_for("flight_management.change_status"))

    flights = query(
        """
        SELECT flight_number, dep_datetime, arr_datetime,
               dep_airport, arr_airport, status
          FROM Flight
         WHERE airline_name = %s
         ORDER BY dep_datetime
        """, (airline,))

    return render_template("flight_management/change_status.html", flights=flights,
                           airline=airline, statuses=ALLOWED_STATUS)
