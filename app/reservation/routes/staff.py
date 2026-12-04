
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

import pymysql

from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    session,
    request
)

from ..database import get_db


staff_bp = Blueprint("staff", __name__, url_prefix="/staff")


def get_staff_account():
    """Return the authenticated staff account, or None."""

    username = session.get("staff_username")

    if not username:
        return None

    db = get_db()

    user = db.execute(
        """
        SELECT username, first_name, last_name, email, airline_name
        FROM Staff
        WHERE username = ?
        """,
        (username,)
    ).fetchone()

    if user is None or not user["airline_name"]:
        return None

    return user


def require_staff():
    """Check staff authentication and return the account."""

    user = get_staff_account()

    if user is None:
        if not session.get("staff_username"):
            flash("Please sign in to access the staff portal.", "error")
            return None, redirect(url_for("auth.login"))

        session.clear()
        flash("You are not authorized to access this page.", "error")
        return None, redirect(url_for("home"))

    return user, None


def get_staff_name(user):
    """Build the staff member's display name."""

    name = " ".join(
        part for part in [
            user.get("first_name"),
            user.get("last_name")
        ] if part
    )

    return name or user["username"]


def get_customer_name_parts(name):
    """Split Customer.name for templates expecting first and last names."""

    if not name:
        return "", ""

    parts = name.strip().split(maxsplit=1)

    first_name = parts[0]
    last_name = parts[1] if len(parts) > 1 else ""

    return first_name, last_name


@staff_bp.route("/ratings")
def flight_ratings():
    """Display flight ratings and customer reviews for the staff airline."""

    user, response = require_staff()

    if response:
        return response

    db = get_db()
    airline = user["airline_name"]

    flights = db.execute(
        """
        SELECT
            f.airline_name,
            f.flight_number,
            f.dep_datetime,
            f.dep_airport,
            f.arr_airport,
            f.arr_datetime,
            COUNT(r.rate) AS review_count,
            ROUND(AVG(r.rate), 2) AS average_rating
        FROM Flight AS f
        LEFT JOIN Review AS r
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

    flight_details = []

    for flight in flights:
        reviews = db.execute(
            """
            SELECT
                r.rate AS rating,
                r.comment,
                NULL AS created_at,
                c.name AS customer_name
            FROM Review AS r
            LEFT JOIN Customer AS c
                ON c.email = r.customer_email
            WHERE r.airline_name = ?
                AND r.flight_number = ?
                AND r.dep_datetime = ?
            ORDER BY r.rate DESC
            """,
            (
                flight["airline_name"],
                flight["flight_number"],
                flight["dep_datetime"]
            )
        ).fetchall()

        for review in reviews:
            first_name, last_name = get_customer_name_parts(
                review["customer_name"]
            )
            review["first_name"] = first_name
            review["last_name"] = last_name

        flight_details.append({
            "flight": flight,
            "reviews": reviews
        })

    return render_template(
        "staff/flight_ratings.html",
        flight_details=flight_details,
        airline=airline,
        staff_name=get_staff_name(user)
    )


@staff_bp.route("/dashboard")
def dashboard():
    """Show the next 30 days of flights for the staff member's airline."""

    user, response = require_staff()

    if response:
        return response

    db = get_db()
    airline = user["airline_name"]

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
            a.num_seats AS capacity,
            (
                SELECT COUNT(*)
                FROM Ticket AS t
                WHERE t.airline_name = f.airline_name
                  AND t.flight_number = f.flight_number
                  AND t.dep_datetime = f.dep_datetime
            ) AS booked_seats
        FROM Flight AS f
        LEFT JOIN Airplane AS a
          ON a.airline_name = f.airline_name
         AND a.airplane_id = f.airplane_id
        WHERE LOWER(f.airline_name) = LOWER(?)
          AND f.dep_datetime >= NOW()
          AND f.dep_datetime < DATE_ADD(NOW(), INTERVAL 30 DAY)
          AND f.status <> 'canceled'
        ORDER BY f.dep_datetime ASC
        """,
        (airline,)
    ).fetchall()

    return render_template(
        "staff/dashboard.html",
        staff_name=get_staff_name(user),
        airline=airline,
        flights=flights
    )


@staff_bp.route("/flights/manage", methods=["GET", "POST"])
def manage_flights():
    """Create and manage flights belonging to the staff member's airline."""

    user, response = require_staff()

    if response:
        return response

    db = get_db()
    airline = user["airline_name"]

    if request.method == "POST":
        flight_number = request.form.get(
            "flight_number", ""
        ).strip().upper()

        departure = request.form.get(
            "dep_airport", ""
        ).strip()

        arrival = request.form.get(
            "arr_airport", ""
        ).strip()

        departure_value = request.form.get(
            "dep_datetime", ""
        ).strip()

        arrival_value = request.form.get(
            "arr_datetime", ""
        ).strip()

        airplane_id = request.form.get(
            "airplane_id", ""
        ).strip()

        price_value = request.form.get(
            "base_price", ""
        ).strip()

        try:
            if not all([
                flight_number,
                departure,
                arrival,
                departure_value,
                arrival_value,
                airplane_id,
                price_value
            ]):
                raise ValueError("Please complete all flight fields.")

            if len(flight_number) > 30:
                raise ValueError("Flight number is too long.")

            if departure == arrival:
                raise ValueError(
                    "Departure and arrival airports must differ."
                )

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

            try:
                base_price = Decimal(price_value)
            except InvalidOperation:
                raise ValueError("Enter a valid ticket price.")

            if not base_price.is_finite() or base_price < 0 or base_price > 1000000:
                raise ValueError("Enter a valid ticket price.")

            departure_airport = db.execute(
                """
                SELECT name
                FROM Airport
                WHERE name = ?
                """,
                (departure,)
            ).fetchone()

            arrival_airport = db.execute(
                """
                SELECT name
                FROM Airport
                WHERE name = ?
                """,
                (arrival,)
            ).fetchone()

            if departure_airport is None or arrival_airport is None:
                raise ValueError(
                    "Select registered departure and arrival airports."
                )

            airplane = db.execute(
                """
                SELECT airplane_id
                FROM Airplane
                WHERE airline_name = ?
                  AND airplane_id = ?
                """,
                (airline, airplane_id)
            ).fetchone()

            if airplane is None:
                raise ValueError(
                    "Select an airplane registered to your airline."
                )

            db.execute(
                """
                INSERT INTO Flight (
                    airline_name,
                    flight_number,
                    dep_airport,
                    dep_datetime,
                    arr_airport,
                    arr_datetime,
                    airplane_id,
                    status,
                    base_price
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'on time', ?)
                """,
                (
                    airline,
                    flight_number,
                    departure,
                    departure_time.strftime("%Y-%m-%d %H:%M:%S"),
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

        except pymysql.err.IntegrityError:
            db.rollback()
            flash(
                "A flight with this airline, number, and departure already exists, "
                "or one of the selected records is invalid.",
                "error"
            )

        return redirect(url_for("staff.manage_flights"))

    airports = db.execute(
        """
        SELECT name, city, country, type
        FROM Airport
        ORDER BY name
        """
    ).fetchall()

    airplanes = db.execute(
        """
        SELECT airplane_id, num_seats, manufacturer, age
        FROM Airplane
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
        FROM Flight AS f
        WHERE LOWER(f.airline_name) = LOWER(?)
          AND f.dep_datetime >= NOW()
        ORDER BY f.dep_datetime
        """,
        (airline,)
    ).fetchall()

    return render_template(
        "staff/manage_flights.html",
        staff_name=get_staff_name(user),
        airline=airline,
        airports=airports,
        airplanes=airplanes,
        flights=flights
    )


@staff_bp.route("/flights/update-status", methods=["POST"])
def update_flight_status():
    """Update a flight status using the professor's permitted values."""

    user, response = require_staff()

    if response:
        return response

    flight_number = request.form.get(
        "flight_number", ""
    ).strip()

    dep_datetime = request.form.get(
        "dep_datetime", ""
    ).strip()

    new_status = request.form.get(
        "status", ""
    ).strip().lower()

    allowed_statuses = {
        "on time",
        "delayed",
        "canceled"
    }

    if (
        not flight_number
        or not dep_datetime
        or new_status not in allowed_statuses
    ):
        flash("Invalid flight status information.", "error")
        return redirect(url_for("staff.manage_flights"))

    db = get_db()

    result = db.execute(
        """
        UPDATE Flight
        SET status = ?
        WHERE LOWER(airline_name) = LOWER(?)
          AND flight_number = ?
          AND dep_datetime = ?
        """,
        (
            new_status,
            user["airline_name"],
            flight_number,
            dep_datetime
        )
    )

    if result.rowcount == 1:
        db.commit()
        flash("Flight status updated successfully.", "success")
    else:
        db.rollback()
        flash(
            "The selected flight could not be found for your airline.",
            "error"
        )

    return redirect(url_for("staff.manage_flights"))


@staff_bp.route("/flights/customers")
def flight_customers():
    """Show passengers booked on a selected airline flight."""

    user, response = require_staff()

    if response:
        return response

    flight_number = request.args.get(
        "flight_number", ""
    ).strip()

    dep_datetime = request.args.get(
        "dep_datetime", ""
    ).strip()

    if not flight_number or not dep_datetime:
        flash("Please select a valid flight.", "error")
        return redirect(url_for("staff.manage_flights"))

    db = get_db()

    flight = db.execute(
        """
        SELECT
            airline_name,
            flight_number,
            dep_datetime,
            dep_airport,
            arr_airport,
            arr_datetime,
            status
        FROM Flight
        WHERE LOWER(airline_name) = LOWER(?)
          AND flight_number = ?
          AND dep_datetime = ?
        """,
        (
            user["airline_name"],
            flight_number,
            dep_datetime
        )
    ).fetchone()

    if flight is None:
        flash(
            "The selected flight was not found for your airline.",
            "error"
        )
        return redirect(url_for("staff.manage_flights"))

    customers = db.execute(
        """
        SELECT
            t.ticket_id,
            t.customer_email,
            t.sold_price,
            t.purchase_datetime AS purchased_at,
            c.name AS customer_name
        FROM Ticket AS t
        LEFT JOIN Customer AS c
          ON c.email = t.customer_email
        WHERE LOWER(t.airline_name) = LOWER(?)
          AND t.flight_number = ?
          AND t.dep_datetime = ?
        ORDER BY t.purchase_datetime ASC
        """,
        (
            user["airline_name"],
            flight_number,
            dep_datetime
        )
    ).fetchall()

    for customer in customers:
        first_name, last_name = get_customer_name_parts(
            customer["customer_name"]
        )
        customer["first_name"] = first_name
        customer["last_name"] = last_name

    return render_template(
        "staff/flight_customers.html",
        airline=user["airline_name"],
        flight=flight,
        customers=customers
    )


@staff_bp.route("/airplanes/manage", methods=["GET", "POST"])
def manage_airplanes():
    """Add and view airplanes belonging to the staff member's airline."""

    user, response = require_staff()

    if response:
        return response

    db = get_db()
    airline = user["airline_name"]

    if request.method == "POST":
        airplane_id = request.form.get(
            "airplane_id", ""
        ).strip().upper()

        seats_value = request.form.get(
            "num_seats", ""
        ).strip()

        manufacturer = request.form.get(
            "manufacturer", ""
        ).strip()

        age_value = request.form.get(
            "age", ""
        ).strip()

        try:
            if not all([
                airplane_id,
                seats_value,
                manufacturer,
                age_value
            ]):
                raise ValueError("Complete all airplane fields.")

            if len(airplane_id) > 50:
                raise ValueError(
                    "Airplane ID must be 50 characters or fewer."
                )

            if len(manufacturer) > 100:
                raise ValueError(
                    "Manufacturer must be 100 characters or fewer."
                )

            try:
                num_seats = int(seats_value)
                age = int(age_value)
            except ValueError:
                raise ValueError(
                    "Number of seats and airplane age must be whole numbers."
                )

            if num_seats < 1 or num_seats > 10000:
                raise ValueError(
                    "Number of seats must be between 1 and 10,000."
                )

            if age < 0:
                raise ValueError("Airplane age cannot be negative.")

            db.execute(
                """
                INSERT INTO Airplane (
                    airline_name,
                    airplane_id,
                    num_seats,
                    manufacturer,
                    age
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    airline,
                    airplane_id,
                    num_seats,
                    manufacturer,
                    age
                )
            )

            db.commit()
            flash("Airplane added successfully.", "success")

        except ValueError as error:
            db.rollback()
            flash(str(error), "error")

        except pymysql.err.IntegrityError:
            db.rollback()
            flash(
                "That airplane ID is already registered for your airline.",
                "error"
            )

        return redirect(url_for("staff.manage_airplanes"))

    airplanes = db.execute(
        """
        SELECT
            airplane_id,
            num_seats,
            manufacturer,
            age
        FROM Airplane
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
    """Register and view shared airports."""

    user, response = require_staff()

    if response:
        return response

    db = get_db()

    if request.method == "POST":
        airport_name = request.form.get(
            "name", ""
        ).strip()

        city = request.form.get(
            "city", ""
        ).strip()

        country = request.form.get(
            "country", ""
        ).strip()

        airport_type = request.form.get(
            "type", ""
        ).strip().lower()

        allowed_types = {
            "domestic",
            "international",
            "both"
        }

        try:
            if not all([
                airport_name,
                city,
                country,
                airport_type
            ]):
                raise ValueError("Complete all airport fields.")

            if any(
                len(value) > 100
                for value in [airport_name, city, country]
            ):
                raise ValueError(
                    "Airport name, city, and country must be "
                    "100 characters or fewer."
                )

            if airport_type not in allowed_types:
                raise ValueError("Select a valid airport type.")

            db.execute(
                """
                INSERT INTO Airport (name, city, country, type)
                VALUES (?, ?, ?, ?)
                """,
                (
                    airport_name,
                    city,
                    country,
                    airport_type
                )
            )

            db.commit()
            flash("Airport added successfully.", "success")

        except ValueError as error:
            db.rollback()
            flash(str(error), "error")

        except pymysql.err.IntegrityError:
            db.rollback()
            flash(
                "That airport name is already registered.",
                "error"
            )

        return redirect(url_for("staff.manage_airports"))

    airports = db.execute(
        """
        SELECT name, city, country, type
        FROM Airport
        ORDER BY name
        """
    ).fetchall()

    return render_template(
        "staff/manage_airports.html",
        airline=user["airline_name"],
        airports=airports
    )


@staff_bp.route("/frequent-customers")
def frequent_customers():
    """Rank customers by ticket purchases during the past 12 months."""

    user, response = require_staff()

    if response:
        return response

    db = get_db()

    customers = db.execute(
        """
        SELECT
            c.name AS customer_name,
            c.email,
            COUNT(t.ticket_id) AS ticket_count,
            MAX(t.purchase_datetime) AS latest_purchase
        FROM Ticket AS t
        JOIN Customer AS c
            ON c.email = t.customer_email
        WHERE LOWER(t.airline_name) = LOWER(?)
          AND t.purchase_datetime IS NOT NULL
          AND t.purchase_datetime >= DATE_SUB(NOW(), INTERVAL 1 YEAR)
          AND t.purchase_datetime <= NOW()
        GROUP BY c.email, c.name
        ORDER BY ticket_count DESC, latest_purchase DESC
        """,
        (user["airline_name"],)
    ).fetchall()

    for customer in customers:
        first_name, last_name = get_customer_name_parts(
            customer["customer_name"]
        )
        customer["first_name"] = first_name
        customer["last_name"] = last_name

    return render_template(
        "staff/frequent_customers.html",
        airline=user["airline_name"],
        customers=customers
    )


@staff_bp.route("/customer-flights")
def customer_flights():
    """Show a customer's completed flight history for the staff airline."""

    user, response = require_staff()

    if response:
        return response

    customer_email = request.args.get(
        "email", ""
    ).strip()

    customer = None
    flights = []

    if customer_email:
        if len(customer_email) > 150:
            flash("Please enter a valid customer email address.", "error")

            return render_template(
                "staff/customer_flights.html",
                airline=user["airline_name"],
                customer_email="",
                customer=None,
                flights=[]
            )

        db = get_db()

        customer = db.execute(
            """
            SELECT name, email
            FROM Customer
            WHERE LOWER(email) = LOWER(?)
            """,
            (customer_email,)
        ).fetchone()

        if customer:
            first_name, last_name = get_customer_name_parts(
                customer["name"]
            )

            customer["first_name"] = first_name
            customer["last_name"] = last_name

            flights = db.execute(
                """
                SELECT
                    t.ticket_id,
                    t.sold_price,
                    t.purchase_datetime AS purchased_at,
                    f.airline_name,
                    f.flight_number,
                    f.dep_airport,
                    f.arr_airport,
                    f.dep_datetime,
                    f.arr_datetime,
                    f.status
                FROM Ticket AS t
                JOIN Flight AS f
                  ON f.airline_name = t.airline_name
                 AND f.flight_number = t.flight_number
                 AND f.dep_datetime = t.dep_datetime
                WHERE LOWER(t.airline_name) = LOWER(?)
                  AND LOWER(t.customer_email) = LOWER(?)
                  AND f.arr_datetime < NOW()
                  AND f.status <> 'canceled'
                ORDER BY f.dep_datetime DESC
                """,
                (
                    user["airline_name"],
                    customer["email"]
                )
            ).fetchall()

    return render_template(
        "staff/customer_flights.html",
        airline=user["airline_name"],
        customer_email=customer_email,
        customer=customer,
        flights=flights
    )


@staff_bp.route("/reports", methods=["GET"])
def ticket_reports():
    """Display airline-specific ticket sales and revenue reports."""

    user, response = require_staff()

    if response:
        return response

    db = get_db()
    today = datetime.now().date()
    airline = user["airline_name"]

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
    start_value = request.args.get(
        "start_date", ""
    ).strip()

    end_value = request.args.get(
        "end_date", ""
    ).strip()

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
                FROM Ticket
                WHERE LOWER(airline_name) = LOWER(?)
                  AND purchase_datetime IS NOT NULL
                  AND purchase_datetime >= ?
                  AND purchase_datetime < ?
                """,
                (
                    airline,
                    start_date,
                    end_exclusive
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
        FROM Ticket
        WHERE LOWER(airline_name) = LOWER(?)
          AND purchase_datetime IS NOT NULL
          AND purchase_datetime >= ?
          AND purchase_datetime < ?
        """,
        (
            airline,
            first_day_last_month,
            first_day_this_month
        )
    ).fetchone()

    # Previous 12 months' ticket sales and revenue.
    last_year = db.execute(
        """
        SELECT
            COUNT(*) AS ticket_count,
            COALESCE(SUM(sold_price), 0) AS revenue
        FROM Ticket
        WHERE LOWER(airline_name) = LOWER(?)
          AND purchase_datetime IS NOT NULL
          AND purchase_datetime >= ?
          AND purchase_datetime < ?
        """,
        (
            airline,
            one_year_ago,
            last_year_end
        )
    ).fetchone()

    # Month-wise sales and revenue.
    monthly_rows = db.execute(
        """
        SELECT
            DATE_FORMAT(purchase_datetime, '%Y-%m') AS sales_month,
            COUNT(*) AS ticket_count,
            COALESCE(SUM(sold_price), 0) AS revenue
        FROM Ticket
        WHERE LOWER(airline_name) = LOWER(?)
          AND purchase_datetime IS NOT NULL
          AND purchase_datetime >= ?
          AND purchase_datetime < ?
        GROUP BY DATE_FORMAT(purchase_datetime, '%Y-%m')
        ORDER BY sales_month
        """,
        (
            airline,
            one_year_ago,
            last_year_end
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
