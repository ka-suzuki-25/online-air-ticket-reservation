
import pymysql

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session
)

from ..database import get_db


reviews_bp = Blueprint(
    "reviews",
    __name__,
    url_prefix="/reviews"
)


def get_logged_in_customer():
    """Return the logged-in customer using the professor's schema."""

    customer_email = session.get("customer_email")

    if not customer_email:
        return None

    db = get_db()

    return db.execute(
        """
        SELECT email, name
        FROM Customer
        WHERE email = ?
        """,
        (customer_email,)
    ).fetchone()


@reviews_bp.route("/", methods=["GET"])
def previous_flights():
    """Display completed flights purchased by the customer."""

    customer = get_logged_in_customer()

    if customer is None:
        flash(
            "Please sign in to view your previous flights.",
            "error"
        )
        return redirect(url_for("auth.login"))

    db = get_db()

    flights = db.execute(
        """
        SELECT
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            t.ticket_id,
            r.rate AS rating,
            r.comment,
            NULL AS review_date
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
        WHERE t.customer_email = ?
          AND f.arr_datetime < NOW()
        ORDER BY f.arr_datetime DESC
        """,
        (customer["email"],)
    ).fetchall()

    return render_template(
        "reviews/previous_flights.html",
        flights=flights
    )


@reviews_bp.route("/submit", methods=["POST"])
def submit_review():
    """Submit a review for a flight purchased and completed by the customer."""

    customer = get_logged_in_customer()

    if customer is None:
        flash(
            "Please sign in before submitting a review.",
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

    comment = request.form.get(
        "comment", ""
    ).strip()

    try:
        rating = int(request.form.get("rating", ""))
    except (ValueError, TypeError):
        flash("Please select a valid rating.", "error")
        return redirect(url_for("reviews.previous_flights"))

    if not 1 <= rating <= 5:
        flash(
            "Rating must be between 1 and 5 stars.",
            "error"
        )
        return redirect(url_for("reviews.previous_flights"))

    if not airline_name or not flight_number or not dep_datetime:
        flash(
            "Invalid flight information.",
            "error"
        )
        return redirect(url_for("reviews.previous_flights"))

    if not comment:
        flash(
            "Please enter a comment for your review.",
            "error"
        )
        return redirect(url_for("reviews.previous_flights"))

    if len(comment) > 2000:
        flash(
            "Your comment cannot exceed 2,000 characters.",
            "error"
        )
        return redirect(url_for("reviews.previous_flights"))

    db = get_db()

    eligible_flight = db.execute(
        """
        SELECT f.flight_number
        FROM Flight AS f
        JOIN Ticket AS t
            ON t.airline_name = f.airline_name
            AND t.flight_number = f.flight_number
            AND t.dep_datetime = f.dep_datetime
        WHERE t.customer_email = ?
          AND f.airline_name = ?
          AND f.flight_number = ?
          AND f.dep_datetime = ?
          AND f.arr_datetime < NOW()
        LIMIT 1
        """,
        (
            customer["email"],
            airline_name,
            flight_number,
            dep_datetime
        )
    ).fetchone()

    if eligible_flight is None:
        flash(
            "You can only review flights you purchased and completed.",
            "error"
        )
        return redirect(url_for("reviews.previous_flights"))

    try:
        db.execute(
            """
            INSERT INTO Review (
                customer_email,
                airline_name,
                flight_number,
                dep_datetime,
                rate,
                comment
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                customer["email"],
                airline_name,
                flight_number,
                dep_datetime,
                rating,
                comment
            )
        )

        db.commit()

        flash(
            "Thank you! Your flight review has been submitted.",
            "success"
        )

    except pymysql.err.IntegrityError:
        db.rollback()

        flash(
            "You have already reviewed this flight.",
            "error"
        )

    return redirect(url_for("reviews.previous_flights"))


@reviews_bp.route("/my-flights", methods=["GET"])
def my_flights():
    """Show the customer's future flight reservations."""

    customer = get_logged_in_customer()

    if customer is None:
        flash(
            "Please sign in to view your flights.",
            "error"
        )
        return redirect(url_for("auth.login"))

    db = get_db()

    flights = db.execute(
        """
        SELECT
            t.ticket_id,
            t.sold_price,
            t.purchase_datetime AS purchased_at,
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            f.status
        FROM Ticket AS t
        JOIN Flight AS f
            ON t.airline_name = f.airline_name
            AND t.flight_number = f.flight_number
            AND t.dep_datetime = f.dep_datetime
        WHERE t.customer_email = ?
          AND f.dep_datetime > NOW()
          AND LOWER(COALESCE(f.status, '')) <> 'canceled'
        ORDER BY f.dep_datetime ASC
        """,
        (customer["email"],)
    ).fetchall()

    return render_template(
        "reviews/my_flights.html",
        flights=flights
    )


@reviews_bp.route("/cancel-ticket", methods=["POST"])
def cancel_ticket():
    """
    Cancel a customer's ticket only when departure is
    more than 24 hours away.
    """

    customer = get_logged_in_customer()

    if customer is None:
        flash(
            "Please sign in to cancel a ticket.",
            "error"
        )
        return redirect(url_for("auth.login"))

    ticket_id = request.form.get(
        "ticket_id", ""
    ).strip()

    try:
        ticket_id = int(ticket_id)
        if ticket_id <= 0:
            raise ValueError
    except (ValueError, TypeError):
        flash(
            "Invalid ticket information.",
            "error"
        )
        return redirect(url_for("reviews.my_flights"))

    db = get_db()

    try:
        db.execute("START TRANSACTION")

        ticket = db.execute(
            """
            SELECT
                t.ticket_id,
                f.dep_datetime,
                f.status
            FROM Ticket AS t
            JOIN Flight AS f
                ON t.airline_name = f.airline_name
                AND t.flight_number = f.flight_number
                AND t.dep_datetime = f.dep_datetime
            WHERE t.ticket_id = ?
              AND t.customer_email = ?
              AND f.dep_datetime > DATE_ADD(NOW(), INTERVAL 24 HOUR)
              AND LOWER(COALESCE(f.status, '')) <> 'canceled'
            FOR UPDATE
            """,
            (ticket_id, customer["email"])
        ).fetchone()

        if ticket is None:
            db.rollback()

            flash(
                "Ticket not found, not owned by you, or departure is within 24 hours.",
                "error"
            )

            return redirect(url_for("reviews.my_flights"))

        db.execute(
            """
            DELETE FROM Ticket
            WHERE ticket_id = ?
              AND customer_email = ?
            """,
            (ticket_id, customer["email"])
        )

        db.commit()

        flash(
            "Your ticket has been cancelled successfully.",
            "success"
        )

    except Exception:
        db.rollback()
        raise

    return redirect(url_for("reviews.my_flights"))
