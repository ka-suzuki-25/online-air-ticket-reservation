"""Customer home page (My Account).

  #5  Customer home page

Bookings (#6, #8, #9) are in bookings.py. Flight search (#7) is the public
search in public.py, which shows Purchase buttons to logged-in customers.
"""
from flask import Blueprint, render_template, session

from .auth import customer_required
from ..sql import query

bp = Blueprint("customer", __name__, url_prefix="/customer")


# ----------------------------------------------------------------- #5 home
@bp.route("/")
@customer_required
def home():
    """Customer home page: only customer features, plus the next few trips."""
    email = session["username"]
    me = query("SELECT name FROM Customer WHERE email = %s", (email,), one=True)
    upcoming = query(
        """
        SELECT t.ticket_id, t.airline_name, t.flight_number, t.dep_datetime,
               t.sold_price, f.dep_airport, f.arr_airport, f.status
          FROM Ticket t
          JOIN Flight f ON f.airline_name  = t.airline_name
                       AND f.flight_number = t.flight_number
                       AND f.dep_datetime  = t.dep_datetime
         WHERE t.customer_email = %s
           AND t.dep_datetime > NOW()
         ORDER BY t.dep_datetime
         LIMIT 5
        """,
        (email,))
    return render_template("customer/home.html", me=me, upcoming=upcoming)
