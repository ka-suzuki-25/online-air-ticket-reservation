from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .auth import staff_required
from ..sql import query, execute

bp = Blueprint("airplane", __name__, url_prefix="/staff/airplane")


@bp.route("/new", methods=["GET", "POST"])
@staff_required
def add_airplane():
    """Staff add an airplane to their own airline. The page also lists every
    airplane the airline owns (the confirmation view the project asks for)."""

    # The airline comes from the session, never from the form, so staff
    # can only add airplanes to the airline they work for.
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
            # TODO(SQL): check whether this airline already has an airplane
            # with this airplane_id ((airline_name, airplane_id) is the key).
            # Use query(..., one=True); it returns None when there is no row.
            existing = None
            if existing is not None:
                error = f"Airplane {airplane_id} already exists for {airline}."

        if error is None:
            # TODO(SQL): insert the new airplane for this airline:
            # airline, airplane_id, num_seats, manufacturer, age.
            # Use execute(...).

            flash(f"Airplane {airplane_id} was added to {airline}.", "success")
            return redirect(url_for("airplane.add_airplane"))

        flash(error, "error")

    # TODO(SQL): all airplanes owned by this airline, for the table below the
    # form. Each row needs airplane_id, num_seats, manufacturer and age.
    # Use query(...); it returns a list of dicts.
    airplanes = []

    return render_template(
        "airplane/add_airplane.html",
        airline=airline,
        airplanes=airplanes,
    )
