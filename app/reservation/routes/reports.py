"""Staff: reports about their airline.

  6. View flight ratings
  (7. Frequent customers, 8. Reports and 9. Earned revenue will be added here.)
"""
from flask import Blueprint, render_template, session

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
