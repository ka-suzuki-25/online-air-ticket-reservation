"""Staff home page (the Staff area's entry point).

Staff features live in their own files:
  flight_management.py  view / create flights, change status
  airplane.py           add airplane
  airport.py            add airport
  reports.py            flight ratings, frequent customers, reports, revenue
"""
from flask import Blueprint, render_template

from .auth import staff_required

bp = Blueprint("staff", __name__, url_prefix="/staff")


@bp.route("/")
@staff_required
def home():
    return render_template("staff/home.html")
