
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    session,
    request
)

from datetime import datetime, timedelta

from ..database import get_db


staff_bp = Blueprint("staff", __name__, url_prefix="/staff")


@staff_bp.route("/ratings")
def flight_ratings():

    # Require an authenticated user.
    user_id = session.get("user_id")

    if not user_id:
        flash("Please sign in to access the staff dashboard.", "error")
        return redirect(url_for("auth.login"))

    db = get_db()

    user = db.execute(
        """
        SELECT id, first_name, role, airline
        FROM users
        WHERE id = ?
        """,
        (user_id,)
    ).fetchone()

    # Verify that the account still exists and has the staff role.
    if user is None or user["role"] != "staff":
        session.clear()
        flash("You are not authorized to access the staff dashboard.", "error")
        return redirect(url_for("home"))

    airline = user["airline"]

    if not airline:
        flash("Your staff account has no airline assigned.", "error")
        return redirect(url_for("home"))

    # Retrieve flights belonging to this staff member's airline.
    flights = db.execute(
        """
        SELECT
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            COUNT(r.rating) AS review_count,
            ROUND(AVG(r.rating), 2) AS average_rating
        FROM flights AS f
        LEFT JOIN reviews AS r
            ON r.airline_name = f.airline_name
            AND r.flight_number = f.flight_number
            AND r.dep_datetime = f.dep_datetime
        WHERE LOWER(f.airline_name) = LOWER(?)
        GROUP BY
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime
        ORDER BY f.dep_datetime DESC
        """,
        (airline,)
    ).fetchall()

    # Retrieve every individual review for each flight.
    flight_details = []

    for flight in flights:
        reviews = db.execute(
            """
            SELECT
                r.rating,
                r.comment,
                r.created_at,
                u.first_name,
                u.last_name
            FROM reviews AS r
            LEFT JOIN users AS u
                ON u.email = r.customer_email
            WHERE r.airline_name = ?
                AND r.flight_number = ?
                AND r.dep_datetime = ?
            ORDER BY r.created_at DESC
            """,
            (
                flight["airline_name"],
                flight["flight_number"],
                flight["dep_datetime"]
            )
        ).fetchall()

        flight_details.append({
            "flight": flight,
            "reviews": reviews
        })

    return render_template(
        "staff/flight_ratings.html",
        flight_details=flight_details,
        airline=airline,
        staff_name=user["first_name"]
    )


@staff_bp.route("/dashboard")
def dashboard():
    """Show the next 30 days of flights for the logged-in staff member's airline."""

    user_id = session.get("user_id")

    if not user_id:
        flash("Please sign in to access the staff dashboard.", "error")
        return redirect(url_for("auth.login"))

    db = get_db()

    user = db.execute(
        """
        SELECT id, first_name, role, airline
        FROM users
        WHERE id = ?
        """,
        (user_id,)
    ).fetchone()

    if user is None or user["role"] != "staff":
        session.clear()
        flash("You are not authorized to access the staff dashboard.", "error")
        return redirect(url_for("home"))

    airline = user["airline"]

    if not airline:
        flash("Your staff account has no airline assigned.", "error")
        return redirect(url_for("home"))

    flights = db.execute(
        """
        SELECT
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            f.status,
            f.airplane_id,
            f.base_price,
            a.capacity,
            (
                SELECT COUNT(*)
                FROM tickets AS t
                WHERE t.airline_name = f.airline_name
                  AND t.flight_number = f.flight_number
                  AND t.dep_datetime = f.dep_datetime
            ) AS booked_seats
        FROM flights AS f
        LEFT JOIN airplanes AS a
          ON a.airline_name = f.airline_name
         AND a.airplane_id = f.airplane_id
        WHERE LOWER(f.airline_name) = LOWER(?)
          AND datetime(f.dep_datetime) >= CURRENT_TIMESTAMP
          AND datetime(f.dep_datetime) < datetime('now', '+30 days')
          AND LOWER(f.status) != 'cancelled'
        ORDER BY datetime(f.dep_datetime) ASC
        """,
        (airline,)
    ).fetchall()

    return render_template(
        "staff/dashboard.html",
        staff_name=user["first_name"],
        airline=airline,
        flights=flights
    )


def get_staff_account():
    """Return the authenticated staff account, or None."""
    user_id = session.get("user_id")

    if not user_id:
        return None

    db = get_db()
    user = db.execute(
        """
        SELECT id, first_name, role, airline
        FROM users
        WHERE id = ?
        """,
        (user_id,)
    ).fetchone()

    if user is None or user["role"] != "staff" or not user["airline"]:
        return None

    return user


@staff_bp.route("/flights/manage", methods=["GET", "POST"])
def manage_flights():
    """Allow staff to create and manage flights for their own airline."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in to access flight management.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to manage airline flights.", "error")
        return redirect(url_for("home"))

    db = get_db()
    airline = user["airline"]

    if request.method == "POST":
        flight_number = request.form.get("flight_number", "").strip().upper()
        departure = request.form.get("dep_airport", "").strip().upper()
        arrival = request.form.get("arr_airport", "").strip().upper()
        departure_value = request.form.get("dep_datetime", "").strip()
        arrival_value = request.form.get("arr_datetime", "").strip()
        airplane_id = request.form.get("airplane_id", "").strip()
        price_value = request.form.get("base_price", "").strip()

        try:
            if not all([
                flight_number, departure, arrival,
                departure_value, arrival_value, airplane_id, price_value
            ]):
                raise ValueError("Please complete all flight fields.")

            if len(flight_number) > 30:
                raise ValueError("Flight number is too long.")

            if departure == arrival:
                raise ValueError("Departure and arrival airports must differ.")

            departure_time = datetime.strptime(
                departure_value, "%Y-%m-%dT%H:%M"
            )
            arrival_time = datetime.strptime(
                arrival_value, "%Y-%m-%dT%H:%M"
            )

            if departure_time <= datetime.now():
                raise ValueError("Departure must be in the future.")

            if arrival_time <= departure_time:
                raise ValueError("Arrival must be after departure.")

            base_price = float(price_value)

            if base_price < 0 or base_price > 1000000:
                raise ValueError("Enter a valid ticket price.")

            airport_codes = {
                row["airport_code"]
                for row in db.execute(
                    "SELECT airport_code FROM airports"
                ).fetchall()
            }

            if departure not in airport_codes or arrival not in airport_codes:
                raise ValueError("Select registered departure and arrival airports.")

            airplane = db.execute(
                """
                SELECT airplane_id
                FROM airplanes
                WHERE airline_name = ?
                  AND airplane_id = ?
                """,
                (airline, airplane_id)
            ).fetchone()

            if airplane is None:
                raise ValueError("Select an airplane registered to your airline.")

            db.execute(
                """
                INSERT INTO flights (
                    airline_name, flight_number, dep_datetime,
                    dep_airport, arr_airport, arr_datetime,
                    airplane_id, status, base_price
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'upcoming', ?)
                """,
                (
                    airline,
                    flight_number,
                    departure_time.strftime("%Y-%m-%d %H:%M:%S"),
                    departure,
                    arrival,
                    arrival_time.strftime("%Y-%m-%d %H:%M:%S"),
                    airplane_id,
                    base_price
                )
            )
            db.commit()
            flash("Flight created successfully.", "success")

        except ValueError as error:
            db.rollback()
            flash(str(error), "error")

        except Exception as error:
            db.rollback()
            # Do not expose database details to the browser.
            if "UNIQUE constraint failed" in str(error):
                flash("A flight with this airline, number, and departure already exists.", "error")
            else:
                raise

        return redirect(url_for("staff.manage_flights"))

    airports = db.execute(
        """
        SELECT airport_code, airport_name, airport_city, airport_country
        FROM airports
        ORDER BY airport_code
        """
    ).fetchall()

    airplanes = db.execute(
        """
        SELECT airplane_id, capacity
        FROM airplanes
        WHERE airline_name = ?
        ORDER BY airplane_id
        """,
        (airline,)
    ).fetchall()

    flights = db.execute(
        """
        SELECT
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            f.status,
            f.airplane_id
        FROM flights AS f
        WHERE LOWER(f.airline_name) = LOWER(?)
          AND datetime(f.dep_datetime) >= CURRENT_TIMESTAMP
        ORDER BY datetime(f.dep_datetime)
        """,
        (airline,)
    ).fetchall()

    return render_template(
        "staff/manage_flights.html",
        staff_name=user["first_name"],
        airline=airline,
        airports=airports,
        airplanes=airplanes,
        flights=flights
    )


@staff_bp.route("/flights/update-status", methods=["POST"])
def update_flight_status():
    """Change the status of a flight belonging to the staff member's airline."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in first.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to update flight status.", "error")
        return redirect(url_for("home"))

    flight_number = request.form.get("flight_number", "").strip()
    dep_datetime = request.form.get("dep_datetime", "").strip()
    new_status = request.form.get("status", "").strip().lower()

    allowed_statuses = {
        "upcoming", "in-progress", "completed", "cancelled"
    }

    if not flight_number or not dep_datetime or new_status not in allowed_statuses:
        flash("Invalid flight status information.", "error")
        return redirect(url_for("staff.manage_flights"))

    db = get_db()

    result = db.execute(
        """
        UPDATE flights
        SET status = ?
        WHERE LOWER(airline_name) = LOWER(?)
          AND flight_number = ?
          AND dep_datetime = ?
        """,
        (new_status, user["airline"], flight_number, dep_datetime)
    )

    if result.rowcount == 1:
        db.commit()
        flash("Flight status updated successfully.", "success")
    else:
        db.rollback()
        flash("The selected flight could not be found for your airline.", "error")

    return redirect(url_for("staff.manage_flights"))


@staff_bp.route("/flights/customers")
def flight_customers():
    """Show passengers booked on a selected flight for the staff member's airline."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in to view flight customers.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to view flight customers.", "error")
        return redirect(url_for("home"))

    flight_number = request.args.get("flight_number", "").strip()
    dep_datetime = request.args.get("dep_datetime", "").strip()

    if not flight_number or not dep_datetime:
        flash("Please select a valid flight.", "error")
        return redirect(url_for("staff.manage_flights"))

    db = get_db()

    flight = db.execute(
        """
        SELECT airline_name, flight_number, dep_datetime,
               dep_airport, arr_airport, arr_datetime, status
        FROM flights
        WHERE LOWER(airline_name) = LOWER(?)
          AND flight_number = ?
          AND dep_datetime = ?
        """,
        (user["airline"], flight_number, dep_datetime)
    ).fetchone()

    if flight is None:
        flash("The selected flight was not found for your airline.", "error")
        return redirect(url_for("staff.manage_flights"))

    customers = db.execute(
        """
        SELECT
            t.ticket_id,
            t.customer_email,
            t.sold_price,
            t.purchased_at,
            u.first_name,
            u.last_name
        FROM tickets AS t
        LEFT JOIN users AS u
          ON LOWER(u.email) = LOWER(t.customer_email)
        WHERE LOWER(t.airline_name) = LOWER(?)
          AND t.flight_number = ?
          AND t.dep_datetime = ?
        ORDER BY t.purchased_at ASC
        """,
        (user["airline"], flight_number, dep_datetime)
    ).fetchall()

    return render_template(
        "staff/flight_customers.html",
        airline=user["airline"],
        flight=flight,
        customers=customers
    )


@staff_bp.route("/airplanes/manage", methods=["GET", "POST"])
def manage_airplanes():
    """Allow staff to add and view airplanes belonging to their own airline."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in to manage airplanes.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to manage airplanes.", "error")
        return redirect(url_for("home"))

    db = get_db()
    airline = user["airline"]

    if request.method == "POST":
        airplane_id = request.form.get("airplane_id", "").strip().upper()
        capacity_value = request.form.get("capacity", "").strip()

        try:
            if not airplane_id or not capacity_value:
                raise ValueError("Enter an airplane ID and seating capacity.")

            if len(airplane_id) > 40:
                raise ValueError("Airplane ID must be 40 characters or fewer.")

            capacity = int(capacity_value)

            if capacity < 1 or capacity > 10000:
                raise ValueError("Capacity must be between 1 and 10,000.")

            db.execute(
                """
                INSERT INTO airplanes (airline_name, airplane_id, capacity)
                VALUES (?, ?, ?)
                """,
                (airline, airplane_id, capacity)
            )
            db.commit()
            flash("Airplane added successfully.", "success")

        except ValueError as error:
            db.rollback()
            flash(str(error), "error")

        except Exception as error:
            db.rollback()
            if "UNIQUE constraint failed" in str(error):
                flash("That airplane ID is already registered for your airline.", "error")
            else:
                raise

        return redirect(url_for("staff.manage_airplanes"))

    airplanes = db.execute(
        """
        SELECT airplane_id, capacity
        FROM airplanes
        WHERE LOWER(airline_name) = LOWER(?)
        ORDER BY airplane_id
        """,
        (airline,)
    ).fetchall()

    return render_template(
        "staff/manage_airplanes.html",
        airline=airline,
        airplanes=airplanes
    )


@staff_bp.route("/airports/manage", methods=["GET", "POST"])
def manage_airports():
    """Allow authorized airline staff to register and view shared airports."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in to manage airports.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to manage airports.", "error")
        return redirect(url_for("home"))

    db = get_db()

    if request.method == "POST":
        airport_code = request.form.get("airport_code", "").strip().upper()
        airport_name = request.form.get("airport_name", "").strip()
        airport_city = request.form.get("airport_city", "").strip()
        airport_country = request.form.get("airport_country", "").strip()

        try:
            if not all([
                airport_code, airport_name, airport_city, airport_country
            ]):
                raise ValueError("Complete all airport fields.")

            if len(airport_code) > 10:
                raise ValueError("Airport code must be 10 characters or fewer.")

            if any(len(value) > 120 for value in [
                airport_name, airport_city, airport_country
            ]):
                raise ValueError("Airport details must be 120 characters or fewer.")

            db.execute(
                """
                INSERT INTO airports (
                    airport_code, airport_name, airport_city, airport_country
                )
                VALUES (?, ?, ?, ?)
                """,
                (airport_code, airport_name, airport_city, airport_country)
            )
            db.commit()
            flash("Airport added successfully.", "success")

        except ValueError as error:
            db.rollback()
            flash(str(error), "error")

        except Exception as error:
            db.rollback()
            if "UNIQUE constraint failed" in str(error):
                flash("That airport code is already registered.", "error")
            else:
                raise

        return redirect(url_for("staff.manage_airports"))

    airports = db.execute(
        """
        SELECT airport_code, airport_name, airport_city, airport_country
        FROM airports
        ORDER BY airport_code
        """
    ).fetchall()

    return render_template(
        "staff/manage_airports.html",
        airline=user["airline"],
        airports=airports
    )

@staff_bp.route("/frequent-customers")
def frequent_customers():
    """Show customers ranked by ticket purchases for this airline."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in to view frequent customers.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to view this report.", "error")
        return redirect(url_for("home"))

    db = get_db()

    customers = db.execute(
        """
        SELECT
            u.first_name,
            u.last_name,
            u.email,
            COUNT(t.ticket_id) AS ticket_count,
            MAX(t.purchased_at) AS latest_purchase
        FROM tickets AS t
        JOIN users AS u
            ON u.email = t.customer_email
        WHERE LOWER(t.airline_name) = LOWER(?)
          AND u.role = 'customer'
          AND t.purchased_at IS NOT NULL
          AND datetime(t.purchased_at) >= datetime('now', '-1 year')
          AND datetime(t.purchased_at) <= datetime('now')
        GROUP BY u.id, u.first_name, u.last_name, u.email
        ORDER BY ticket_count DESC, latest_purchase DESC
        """,
        (user["airline"],)
    ).fetchall()

    return render_template(
        "staff/frequent_customers.html",
        airline=user["airline"],
        customers=customers
    )


@staff_bp.route("/customer-flights")
def customer_flights():
    """Show a customer's flight history for the staff member's airline."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in to view customer flight history.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to view customer flight history.", "error")
        return redirect(url_for("home"))

    customer_email = request.args.get("email", "").strip()

    customer = None
    flights = []

    if customer_email:
        if len(customer_email) > 254:
            flash("Please enter a valid customer email address.", "error")
            return render_template(
                "staff/customer_flights.html",
                airline=user["airline"],
                customer_email="",
                customer=None,
                flights=[]
            )

        db = get_db()

        customer = db.execute(
            """
            SELECT first_name, last_name, email
            FROM users
            WHERE LOWER(email) = LOWER(?)
              AND role = 'customer'
            """,
            (customer_email,)
        ).fetchone()

        if customer:
            flights = db.execute(
                """
                SELECT
                    t.ticket_id,
                    t.sold_price,
                    t.purchased_at,
                    f.airline_name,
                    f.flight_number,
                    f.dep_airport,
                    f.arr_airport,
                    f.dep_datetime,
                    f.arr_datetime,
                    f.status
                FROM tickets AS t
                JOIN flights AS f
                  ON f.airline_name = t.airline_name
                 AND f.flight_number = t.flight_number
                 AND f.dep_datetime = t.dep_datetime
                WHERE LOWER(t.airline_name) = LOWER(?)
                  AND LOWER(t.customer_email) = LOWER(?)
                  AND LOWER(f.status) = 'completed'
                  AND datetime(f.arr_datetime) < datetime('now')
                ORDER BY f.dep_datetime DESC
                """,
                (user["airline"], customer["email"])
            ).fetchall()

    return render_template(
        "staff/customer_flights.html",
        airline=user["airline"],
        customer_email=customer_email,
        customer=customer,
        flights=flights

    )

@staff_bp.route("/reports", methods=["GET"])
def ticket_reports():
    """Display airline-specific ticket sales and revenue reports."""

    user = get_staff_account()

    if user is None:
        if not session.get("user_id"):
            flash("Please sign in to view ticket reports.", "error")
            return redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to view ticket reports.", "error")
        return redirect(url_for("home"))

    db = get_db()
    today = datetime.now().date()
    airline = user["airline"]

    # Previous calendar month.
    first_day_this_month = today.replace(day=1)

    if first_day_this_month.month == 1:
        first_day_last_month = first_day_this_month.replace(
            year=first_day_this_month.year - 1,
            month=12
        )
    else:
        first_day_last_month = first_day_this_month.replace(
            month=first_day_this_month.month - 1
        )

    # Previous 12 months through today.
    try:
        one_year_ago = today.replace(year=today.year - 1)
    except ValueError:
        one_year_ago = today.replace(
            year=today.year - 1,
            month=2,
            day=28
        )

    last_year_end = today + timedelta(days=1)

    # Optional custom date range.
    start_value = request.args.get("start_date", "").strip()
    end_value = request.args.get("end_date", "").strip()

    custom_report = None
    date_error = None

    if start_value or end_value:
        try:
            if not start_value or not end_value:
                raise ValueError

            start_date = datetime.strptime(
                start_value, "%Y-%m-%d"
            ).date()

            end_date = datetime.strptime(
                end_value, "%Y-%m-%d"
            ).date()

            if start_date > end_date or end_date > today:
                raise ValueError

            end_exclusive = end_date + timedelta(days=1)

            custom_report = db.execute(
                """
                SELECT
                    COUNT(*) AS ticket_count,
                    COALESCE(SUM(sold_price), 0) AS revenue
                FROM tickets
                WHERE LOWER(airline_name) = LOWER(?)
                  AND purchased_at IS NOT NULL
                  AND datetime(purchased_at) >= datetime(?)
                  AND datetime(purchased_at) < datetime(?)
                """,
                (
                    airline,
                    start_date.isoformat(),
                    end_exclusive.isoformat()
                )
            ).fetchone()

        except ValueError:
            date_error = (
                "Please enter a valid date range. "
                "The start date must be before or equal to the end date, "
                "and dates cannot be in the future."
            )

    # Previous calendar month's ticket sales and revenue.
    last_month = db.execute(
        """
        SELECT
            COUNT(*) AS ticket_count,
            COALESCE(SUM(sold_price), 0) AS revenue
        FROM tickets
        WHERE LOWER(airline_name) = LOWER(?)
          AND purchased_at IS NOT NULL
          AND datetime(purchased_at) >= datetime(?)
          AND datetime(purchased_at) < datetime(?)
        """,
        (
            airline,
            first_day_last_month.isoformat(),
            first_day_this_month.isoformat()
        )
    ).fetchone()

    # Previous 12 months' ticket sales and revenue.
    last_year = db.execute(
        """
        SELECT
            COUNT(*) AS ticket_count,
            COALESCE(SUM(sold_price), 0) AS revenue
        FROM tickets
        WHERE LOWER(airline_name) = LOWER(?)
          AND purchased_at IS NOT NULL
          AND datetime(purchased_at) >= datetime(?)
          AND datetime(purchased_at) < datetime(?)
        """,
        (
            airline,
            one_year_ago.isoformat(),
            last_year_end.isoformat()
        )
    ).fetchone()

    # Month-wise sales and revenue.
    monthly_rows = db.execute(
        """
        SELECT
            substr(purchased_at, 1, 7) AS sales_month,
            COUNT(*) AS ticket_count,
            COALESCE(SUM(sold_price), 0) AS revenue
        FROM tickets
        WHERE LOWER(airline_name) = LOWER(?)
          AND purchased_at IS NOT NULL
          AND datetime(purchased_at) >= datetime(?)
          AND datetime(purchased_at) < datetime(?)
        GROUP BY substr(purchased_at, 1, 7)
        ORDER BY sales_month
        """,
        (
            airline,
            one_year_ago.isoformat(),
            last_year_end.isoformat()
        )
    ).fetchall()

    monthly_sales_lookup = {
        row["sales_month"]: {
            "ticket_count": row["ticket_count"],
            "revenue": float(row["revenue"])
        }
        for row in monthly_rows
    }

    # Include months with zero sales.
    monthly_sales = []
    current_month = one_year_ago.replace(day=1)
    final_month = today.replace(day=1)

    while current_month <= final_month:
        month_key = current_month.strftime("%Y-%m")

        values = monthly_sales_lookup.get(
            month_key,
            {
                "ticket_count": 0,
                "revenue": 0.0
            }
        )

        monthly_sales.append({
            "month": current_month.strftime("%B %Y"),
            "ticket_count": values["ticket_count"],
            "revenue": values["revenue"]
        })

        if current_month.month == 12:
            current_month = current_month.replace(
                year=current_month.year + 1,
                month=1
            )
        else:
            current_month = current_month.replace(
                month=current_month.month + 1
            )

    return render_template(
        "staff/reports.html",
        airline=airline,
        today=today.isoformat(),
        start_date=start_value,
        end_date=end_value,
        custom_report=custom_report,
        date_error=date_error,
        last_month=last_month,
        last_year=last_year,
        monthly_sales=monthly_sales
    )
