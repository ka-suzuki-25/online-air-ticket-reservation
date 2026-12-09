"""Use case: Airline Staff
Add a new airport in the system"""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from .auth import staff_required
from ..sql import query, execute

bp = Blueprint("airport", __name__, url_prefix="/staff/airport")


AIRPORT_TYPES = ["domestic", "international", "both"]


@bp.route("/new", methods=["GET", "POST"])
@staff_required
def add_airport():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        city = request.form.get("city", "").strip()
        country = request.form.get("country", "").strip()
        airport_type = request.form.get("type", "")

        error = None
        if not all([name, city, country, airport_type]):
            error = "Please fill in all fields."
        elif airport_type not in AIRPORT_TYPES:
            error = "Please choose a valid airport type."
        elif len(name) > 100 or len(city) > 100 or len(country) > 100:
            error = "Each field must be 100 characters or fewer."
        elif query(
            "SELECT name FROM Airport WHERE name = %s",
            (name,),
            one=True
        ) is not None:
            error = f"Airport {name} already exists."

        if error is None:
            execute(
                """
                INSERT INTO Airport (name, city, country, type)
                VALUES (%s, %s, %s, %s)
                """,
                (name, city, country, airport_type)
            )
            flash(f"Airport {name} was added.", "success")
            return redirect(url_for("airport.add_airport"))

        flash(error, "error")

    return render_template("airport/add_airport.html", airport_types=AIRPORT_TYPES)
