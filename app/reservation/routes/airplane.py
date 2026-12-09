"""Use case: Airline Staff
Add an airplane in the system"""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .auth import staff_required
from ..sql import query, execute

bp = Blueprint("airplane", __name__, url_prefix="/staff/airplane")


@bp.route("/new", methods=["GET", "POST"])
@staff_required
def add_airplane():
    airline = session["airline_name"]

    if request.method == "POST":
        airplane_id = request.form.get("airplane_id", "").strip()
        num_seats = request.form.get("num_seats", "").strip()
        manufacturer = request.form.get("manufacturer", "").strip()
        age = request.form.get("age", "").strip()

        error = None
        if not all([airplane_id, num_seats, manufacturer, age]):
            error = "Please fill in all fields."
        elif not num_seats.isdigit() or int(num_seats) < 1:
            error = "Number of seats must be a whole number of at least 1."
        elif not age.isdigit():
            error = "Age must be a whole number of years (0 or more)."
        elif len(airplane_id) > 50 or len(manufacturer) > 100:
            error = "Airplane ID or manufacturer is too long."
        else:
            existing = query(
                "SELECT * FROM Airplane WHERE airline_name = %s AND airplane_id = %s",
                (airline, airplane_id),
                one=True,
            )
            if existing is not None:
                error = f"Airplane {airplane_id} already exists for {airline}."

        if error is None:
            # TODO(SQL): insert the new airplane for this airline:
            # airline, airplane_id, num_seats, manufacturer, age.
            # Use execute(...).
            execute(
                """
                INSERT INTO Airplane (airline_name, airplane_id, num_seats, manufacturer, age)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (airline, airplane_id, num_seats, manufacturer, age)
            )

            flash(f"Airplane {airplane_id} was added to {airline}.", "success")
            return redirect(url_for("airplane.add_airplane"))

        flash(error, "error")

    # TODO(SQL): all airplanes owned by this airline, for the table below the
    # form. Each row needs airplane_id, num_seats, manufacturer and age.
    # Use query(...); it returns a list of dicts.
    airplanes = query(
                "SELECT airplane_id, num_seats, manufacturer, age FROM Airplane WHERE airline_name = %s Order BY airplane_id",
                (airline,)
            )

    return render_template(
        "airplane/add_airplane.html",
        airline=airline,
        airplanes=airplanes,
    )
