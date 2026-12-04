
from decimal import Decimal, ROUND_HALF_UP

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, session
)

from ..database import get_db


flights_bp = Blueprint("flights", __name__)


def find_flights(db, departure, arrival, travel_date):
    """
    Search future flights using airport names, cities, or countries.
    Uses the professor's Airport and Flight tables.
    """

    return db.execute(
        """
        SELECT
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            f.status,
            f.base_price
        FROM Flight AS f
        LEFT JOIN Airport AS dep
            ON LOWER(dep.name) = LOWER(f.dep_airport)
        LEFT JOIN Airport AS arr
            ON LOWER(arr.name) = LOWER(f.arr_airport)
        WHERE (
                LOWER(f.dep_airport) LIKE LOWER(?)
                OR LOWER(COALESCE(dep.name, '')) LIKE LOWER(?)
                OR LOWER(COALESCE(dep.city, '')) LIKE LOWER(?)
                OR LOWER(COALESCE(dep.country, '')) LIKE LOWER(?)
              )
          AND (
                LOWER(f.arr_airport) LIKE LOWER(?)
                OR LOWER(COALESCE(arr.name, '')) LIKE LOWER(?)
                OR LOWER(COALESCE(arr.city, '')) LIKE LOWER(?)
                OR LOWER(COALESCE(arr.country, '')) LIKE LOWER(?)
              )
          AND DATE(f.dep_datetime) = ?
          AND LOWER(COALESCE(f.status, '')) <> 'canceled'
          AND f.dep_datetime >= NOW()
        ORDER BY f.dep_datetime
        """,
        (
            f"%{departure}%",
            f"%{departure}%",
            f"%{departure}%",
            f"%{departure}%",
            f"%{arrival}%",
            f"%{arrival}%",
            f"%{arrival}%",
            f"%{arrival}%",
            travel_date
        )
    ).fetchall()


@flights_bp.route("/flights/search", methods=["GET"])
def search_flights():

    departure = request.args.get("departure", "").strip()
    arrival = request.args.get("arrival", "").strip()
    travel_date = request.args.get("travel_date", "").strip()
    trip_type = request.args.get(
        "trip_type", "one_way"
    ).strip().lower()
    return_date = request.args.get("return_date", "").strip()

    results = []
    return_results = []
    searched = False
    error = None

    if departure or arrival or travel_date:
        searched = True

        if trip_type not in ("one_way", "round_trip"):
            error = "Please select a valid trip type."

        elif not departure or not arrival or not travel_date:
            error = (
                "Please provide a departure, destination, "
                "and travel date."
            )

        elif departure.casefold() == arrival.casefold():
            error = (
                "Departure and destination must be different."
            )

        elif trip_type == "round_trip" and not return_date:
            error = (
                "Please provide a return date for a round trip."
            )

        elif trip_type == "round_trip" and return_date <= travel_date:
            error = (
                "The return date must be after the departure date."
            )

        else:
            db = get_db()

            results = find_flights(
                db, departure, arrival, travel_date
            )

            if trip_type == "round_trip":
                return_results = find_flights(
                    db, arrival, departure, return_date
                )

    return render_template(
        "flights/search_results.html",
        results=results,
        return_results=return_results,
        departure=departure,
        arrival=arrival,
        travel_date=travel_date,
        trip_type=trip_type,
        return_date=return_date,
        searched=searched,
        error=error
    )


@flights_bp.route("/flight-status", methods=["GET"])
def flight_status():

    flight_number = request.args.get(
        "flight_number", ""
    ).strip()

    airline_name = request.args.get(
        "airline_name", ""
    ).strip()

    dep_date = request.args.get(
        "dep_date", ""
    ).strip()

    flight = None
    searched = False
    error = None

    if flight_number or airline_name or dep_date:
        searched = True

        if not flight_number or not airline_name:
            error = (
                "Please enter both the airline name "
                "and flight number."
            )

        else:
            db = get_db()

            if dep_date:
                flight = db.execute(
                    """
                    SELECT
                        airline_name,
                        flight_number,
                        dep_datetime,
                        dep_airport,
                        arr_airport,
                        arr_datetime,
                        status
                    FROM Flight
                    WHERE LOWER(airline_name) = LOWER(?)
                      AND LOWER(flight_number) = LOWER(?)
                      AND (
                            DATE(dep_datetime) = ?
                            OR DATE(arr_datetime) = ?
                          )
                    ORDER BY dep_datetime
                    LIMIT 1
                    """,
                    (
                        airline_name,
                        flight_number,
                        dep_date,
                        dep_date
                    )
                ).fetchone()

            else:
                flight = db.execute(
                    """
                    SELECT
                        airline_name,
                        flight_number,
                        dep_datetime,
                        dep_airport,
                        arr_airport,
                        arr_datetime,
                        status
                    FROM Flight
                    WHERE LOWER(airline_name) = LOWER(?)
                      AND LOWER(flight_number) = LOWER(?)
                    ORDER BY dep_datetime DESC
                    LIMIT 1
                    """,
                    (airline_name, flight_number)
                ).fetchone()

            if dep_date and flight is None:
                error = (
                    "No matching flight was found for that "
                    "arrival or departure date."
                )

    return render_template(
        "flights/status.html",
        flight=flight,
        flight_number=flight_number,
        airline_name=airline_name,
        dep_date=dep_date,
        searched=searched,
        error=error
    )


@flights_bp.route("/flights/purchase", methods=["POST"])
def purchase_ticket():
    """
    Purchase a ticket using the professor's MySQL schema.

    Ticket IDs are allocated as integers because the professor's
    Ticket.ticket_id column is an INT primary key without
    AUTO_INCREMENT.

    A shared Airline row is locked during ID allocation so
    concurrent purchases cannot allocate the same ticket ID.
    """

    customer_email = session.get("customer_email")

    if not customer_email:
        flash(
            "Please sign in before purchasing a ticket.",
            "error"
        )
        return redirect(url_for("auth.login"))

    db = get_db()

    customer = db.execute(
        """
        SELECT email, name
        FROM Customer
        WHERE email = ?
        """,
        (customer_email,)
    ).fetchone()

    if customer is None:
        session.clear()
        flash(
            "Please sign in with a valid customer account.",
            "error"
        )
        return redirect(url_for("auth.login"))

    airline_name = request.form.get(
        "airline_name", ""
    ).strip()

    flight_number = request.form.get(
        "flight_number", ""
    ).strip()

    dep_datetime = request.form.get(
        "dep_datetime", ""
    ).strip()

    if not airline_name or not flight_number or not dep_datetime:
        flash("Invalid flight information.", "error")
        return redirect(url_for("flights.search_flights"))

    try:
        # Lock one shared Airline row first. This serializes ticket ID
        # allocation across purchases for different airlines/flights.
        lock_row = db.execute(
            """
            SELECT name
            FROM Airline
            ORDER BY name
            LIMIT 1
            FOR UPDATE
            """
        ).fetchone()

        if lock_row is None:
            db.rollback()
            flash(
                "No airline is available in the database.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        flight = db.execute(
            """
            SELECT
                airline_name,
                flight_number,
                dep_datetime,
                airplane_id,
                status,
                base_price,
                (dep_datetime > NOW()) AS is_future
            FROM Flight
            WHERE airline_name = ?
              AND flight_number = ?
              AND dep_datetime = ?
            FOR UPDATE
            """,
            (
                airline_name,
                flight_number,
                dep_datetime
            )
        ).fetchone()

        if flight is None:
            db.rollback()
            flash(
                "The selected flight could not be found.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        if str(flight["status"] or "").lower() == "canceled":
            db.rollback()
            flash(
                "Tickets cannot be purchased for a canceled flight.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        if not flight["is_future"]:
            db.rollback()
            flash(
                "Tickets cannot be purchased for a past flight.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        if not flight["airplane_id"]:
            db.rollback()
            flash(
                "This flight does not have an assigned airplane.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        airplane = db.execute(
            """
            SELECT num_seats
            FROM Airplane
            WHERE airline_name = ?
              AND airplane_id = ?
            """,
            (
                flight["airline_name"],
                flight["airplane_id"]
            )
        ).fetchone()

        if airplane is None:
            db.rollback()
            flash(
                "The assigned airplane could not be found.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        capacity = int(airplane["num_seats"])

        if capacity <= 0:
            db.rollback()
            flash(
                "The assigned airplane has an invalid seat capacity.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        booking_result = db.execute(
            """
            SELECT COUNT(*) AS booked_count
            FROM Ticket
            WHERE airline_name = ?
              AND flight_number = ?
              AND dep_datetime = ?
            """,
            (
                airline_name,
                flight_number,
                flight["dep_datetime"]
            )
        ).fetchone()

        booked = int(booking_result["booked_count"])

        if booked >= capacity:
            db.rollback()
            flash(
                "Sorry, this flight is fully booked.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        if flight["base_price"] is None:
            db.rollback()
            flash(
                "The flight does not have a valid ticket price.",
                "error"
            )
            return redirect(url_for("flights.search_flights"))

        base_price = Decimal(str(flight["base_price"]))

        # Apply the 25% surcharge when at least 60% of seats are booked.
        if booked / capacity >= 0.60:
            sold_price = (
                base_price * Decimal("1.25")
            ).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )
        else:
            sold_price = base_price.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )

        # Allocate a unique integer ticket ID.
        ticket_result = db.execute(
            """
            SELECT COALESCE(MAX(ticket_id), 0) + 1
                AS next_ticket_id
            FROM Ticket
            """
        ).fetchone()

        ticket_id = int(ticket_result["next_ticket_id"])

        db.execute(
            """
            INSERT INTO Ticket (
                ticket_id,
                airline_name,
                flight_number,
                dep_datetime,
                customer_email,
                sold_price,
                purchase_datetime
            )
            VALUES (?, ?, ?, ?, ?, ?, NOW())
            """,
            (
                ticket_id,
                airline_name,
                flight_number,
                flight["dep_datetime"],
                customer["email"],
                sold_price
            )
        )

        db.commit()

        flash(
            f"Ticket purchased successfully! "
            f"Ticket ID: {ticket_id}. "
            f"Price: ${sold_price:.2f}",
            "success"
        )

        return redirect(url_for("reviews.my_flights"))

    except Exception:
        db.rollback()
        raise
