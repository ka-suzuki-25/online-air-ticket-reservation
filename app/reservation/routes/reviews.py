"""Use case: Customer
Give Ratings and Comment on previous flights"""
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session
)

from .auth import customer_required
from ..sql import query, execute


bp = Blueprint(
    "reviews",
    __name__,
    url_prefix="/reviews"
)


@bp.route("/", methods=["GET"])
@customer_required
def previous_flights():
    email = session["username"]
    # A previous flight: the customer holds a ticket and it has already
    # arrived. Canceled flights never took place, so they are excluded.
    flights = query(
        """
        SELECT DISTINCT
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            r.rate AS rating,
            r.comment

        FROM Ticket AS t

        JOIN Flight AS f
            ON t.airline_name = f.airline_name
            AND t.flight_number = f.flight_number
            AND t.dep_datetime = f.dep_datetime

        LEFT JOIN Review AS r
            ON r.customer_email = t.customer_email
            AND r.airline_name = f.airline_name
            AND r.flight_number = f.flight_number
            AND r.dep_datetime = f.dep_datetime

        WHERE t.customer_email = %s
            AND f.arr_datetime <= NOW()
            AND f.status <> 'canceled'

        ORDER BY f.arr_datetime DESC
        """,
        (email,)
    )

    return render_template(
        "reviews/previous_flights.html",
        flights=flights
    )


@bp.route("/submit", methods=["POST"])
@customer_required
def submit_review():
    """Rate and comment on a previous flight."""

    email = session["username"]

    airline_name = request.form.get("airline_name", "").strip()
    flight_number = request.form.get("flight_number", "").strip()
    dep_datetime = request.form.get("dep_datetime", "").strip()
    comment = request.form.get("comment", "").strip()

    try:
        rating = int(request.form.get("rating", ""))
    except (ValueError, TypeError):
        flash("Please select a valid rating.", "error")
        return redirect(url_for("reviews.previous_flights"))

    if not 1 <= rating <= 5:
        flash("Rating must be between 1 and 5 stars.", "error")
        return redirect(url_for("reviews.previous_flights"))

    if not airline_name or not flight_number or not dep_datetime:
        flash("Invalid flight information.", "error")
        return redirect(url_for("reviews.previous_flights"))

    if not comment:
        flash("Please enter a comment for your review.", "error")
        return redirect(url_for("reviews.previous_flights"))

    if len(comment) > 2000:
        flash("Your comment cannot exceed 2,000 characters.", "error")
        return redirect(url_for("reviews.previous_flights"))

    # Verify that this customer purchased a ticket for this flight
    # and that the flight has already taken place.
    eligible_flight = query(
        """
        SELECT f.flight_number

        FROM Flight AS f

        JOIN Ticket AS t
            ON t.airline_name = f.airline_name
            AND t.flight_number = f.flight_number
            AND t.dep_datetime = f.dep_datetime

        WHERE t.customer_email = %s
            AND f.airline_name = %s
            AND f.flight_number = %s
            AND f.dep_datetime = %s
            AND f.arr_datetime <= NOW()
            AND f.status <> 'canceled'

        LIMIT 1
        """,
        (email, airline_name, flight_number, dep_datetime),
        one=True
    )

    if eligible_flight is None:
        flash(
            "You can only review flights you purchased and have taken.",
            "error"
        )
        return redirect(url_for("reviews.previous_flights"))

    # Review's primary key is (customer, flight), so one review per flight.
    existing = query(
        """
        SELECT customer_email
        FROM Review
        WHERE customer_email = %s
            AND airline_name = %s
            AND flight_number = %s
            AND dep_datetime = %s
        """,
        (email, airline_name, flight_number, dep_datetime),
        one=True
    )

    if existing is not None:
        flash("You have already reviewed this flight.", "error")
        return redirect(url_for("reviews.previous_flights"))

    execute(
        """
        INSERT INTO Review (
            customer_email,
            airline_name,
            flight_number,
            dep_datetime,
            rate,
            comment
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (email, airline_name, flight_number, dep_datetime, rating, comment)
    )

    flash("Thank you! Your flight review has been submitted.", "success")

    return redirect(url_for("reviews.previous_flights"))
