"""Staff: reports about their airline.

  6. View flight ratings
  7. View frequent customers, and the flights one customer has taken
  9. View earned revenue
  (8. Reports will be added here.)
"""
from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)

from .auth import staff_required
from ..sql import query

bp = Blueprint("reports", __name__, url_prefix="/staff/reports")


@bp.route("/ratings")
@staff_required
def flight_ratings():
    airline = session["airline_name"]

    # Flights of this staff member's airline, with review count and average.
    flights = query(
        """
        SELECT f.airline_name, f.flight_number, f.dep_datetime,
               f.dep_airport, f.arr_airport, f.arr_datetime,
               COUNT(r.rate)         AS review_count,
               ROUND(AVG(r.rate), 2) AS average_rating
          FROM Flight AS f
          LEFT JOIN Review AS r
            ON r.airline_name  = f.airline_name
           AND r.flight_number = f.flight_number
           AND r.dep_datetime  = f.dep_datetime
         WHERE f.airline_name = %s
         GROUP BY f.airline_name, f.flight_number, f.dep_datetime,
                  f.dep_airport, f.arr_airport, f.arr_datetime
         ORDER BY f.dep_datetime DESC
        """, (airline,))

    # Every individual review for each flight.
    flight_details = []
    for flight in flights:
        reviews = query(
            """
            SELECT r.rate    AS rating,
                   r.comment,
                   c.name    AS first_name
              FROM Review AS r
              LEFT JOIN Customer AS c
                ON c.email = r.customer_email
             WHERE r.airline_name  = %s
               AND r.flight_number = %s
               AND r.dep_datetime  = %s
            """,
            (flight["airline_name"], flight["flight_number"],
             flight["dep_datetime"]))
        flight_details.append({"flight": flight, "reviews": reviews})

    return render_template(
        "reports/flight_ratings.html",
        flight_details=flight_details,
        airline=airline,
        staff_name=session["username"]
    )


@bp.route("/frequent-customers")
@staff_required
def frequent_customers():
    """Top 10 customers by how many flights of this airline they took in the
    last year; the first one(s) are the most frequent customer."""
    airline = session["airline_name"]

    customers = query(
        """
        SELECT c.email, c.name, COUNT(t.ticket_id) AS flight_count
          FROM Customer AS c
          JOIN Ticket AS t
            ON t.customer_email = c.email
         WHERE t.airline_name = %s
           AND t.dep_datetime >= NOW() - INTERVAL 1 YEAR
           AND t.dep_datetime <= NOW()
         GROUP BY c.email, c.name
         ORDER BY flight_count DESC, c.name ASC
         LIMIT 10
        """,
        (airline,)
    )

    # The most frequent customer: everyone tied for the highest count.
    top_count = customers[0]["flight_count"] if customers else 0
    top_customers = [c for c in customers if c["flight_count"] == top_count]

    return render_template(
        "reports/frequent_customers.html",
        airline=airline,
        customers=customers,
        top_customers=top_customers,
    )


@bp.route("/customer-flights")
@staff_required
def customer_flights():
    """All flights one customer has taken on this airline."""
    airline = session["airline_name"]
    email = request.args.get("email", "").strip()

    if not email:
        flash("Choose a customer to see their flights.", "error")
        return redirect(url_for("reports.frequent_customers"))

    customer = query(
        "SELECT email, name FROM Customer WHERE email = %s",
        (email,),
        one=True
    )

    if customer is None:
        flash("No customer found with email %s." % email, "error")
        return redirect(url_for("reports.frequent_customers"))

    flights = query(
        """
        SELECT f.flight_number, f.dep_datetime, f.arr_datetime,
               f.dep_airport, dep.city AS dep_city,
               f.arr_airport, arr.city AS arr_city,
               f.status
          FROM Flight AS f
          JOIN Airport AS dep ON f.dep_airport = dep.name
          JOIN Airport AS arr ON f.arr_airport = arr.name
          JOIN Ticket AS t ON t.airline_name = f.airline_name
                           AND t.flight_number = f.flight_number
                           AND t.dep_datetime = f.dep_datetime
         WHERE f.airline_name = %s
           AND t.customer_email = %s
           AND f.dep_datetime < NOW()
         ORDER BY f.dep_datetime DESC
        """,
        (airline, email)
    )

    return render_template(
        "reports/customer_flights.html",
        airline=airline,
        customer=customer,
        flights=flights,
    )


@bp.route("/revenue")
@staff_required
def revenue():
    airline = session["airline_name"]

    last_month = query(
        """
        SELECT SUM(sold_price) AS revenue
          FROM Ticket
         WHERE airline_name = %s
           AND purchase_datetime >= NOW() - INTERVAL 1 MONTH
           AND purchase_datetime <= NOW()
        """,
        (airline,),
        one=True
    )

    last_year = query(
        """
        SELECT SUM(sold_price) AS revenue
          FROM Ticket
         WHERE airline_name = %s
           AND purchase_datetime >= NOW() - INTERVAL 1 YEAR
           AND purchase_datetime <= NOW()
        """,
        (airline,),
        one=True
    )

    # SUM() gives NULL when nothing was sold, so show 0 instead.
    return render_template(
        "reports/revenue.html",
        airline=airline,
        last_month_revenue=(last_month or {}).get("revenue") or 0,
        last_year_revenue=(last_year or {}).get("revenue") or 0,
    )
