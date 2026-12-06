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

bp = Blueprint("staff", __name__, url_prefix="/staff")

ALLOWED_STATUS = ("on time", "delayed", "canceled")


@bp.route("/")
@staff_required
def home():
    return render_template("staff/home.html")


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
        return redirect(url_for("staff.change_status"))

    flights = query(
        """
        SELECT flight_number, dep_datetime, arr_datetime,
               dep_airport, arr_airport, status
          FROM Flight
         WHERE airline_name = %s
         ORDER BY dep_datetime
        """, (airline,))

    return render_template("staff/change_status.html", flights=flights,
                           airline=airline, statuses=ALLOWED_STATUS)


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
        "staff/flight_ratings.html",
        flight_details=flight_details,
        airline=airline,
        staff_name=session["username"]
    )
