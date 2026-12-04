
import re
import hashlib
from datetime import date

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session
)

from ..database import get_db


auth_bp = Blueprint("auth", __name__)


def hash_password(password):
    """Hash a password using the project's MD5 convention."""
    return hashlib.md5(password.encode("utf-8")).hexdigest()


def valid_email(email):
    """Perform basic email validation."""
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email))


def valid_date(value):
    """Validate a date submitted through an HTML date field."""
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------
# CUSTOMER REGISTRATION
# ---------------------------------------------------------

@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()

        date_of_birth = request.form.get("date_of_birth", "").strip()

        building_number = request.form.get("building_number", "").strip()
        street = request.form.get("street", "").strip()
        city = request.form.get("city", "").strip()
        state = request.form.get("state", "").strip()
        phone_number = request.form.get("phone_number", "").strip()

        passport_number = request.form.get("passport_number", "").strip()
        passport_expiration = request.form.get(
            "passport_expiration", ""
        ).strip()
        passport_country = request.form.get(
            "passport_country", ""
        ).strip()

        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Validate required fields.
        if not all([
            first_name, last_name, email, date_of_birth,
            building_number, street, city, state, phone_number,
            passport_number, passport_expiration, passport_country,
            password, confirm_password
        ]):
            flash("Please complete all required fields.", "error")
            return render_template("auth/register.html")

        # Validate email.
        if not valid_email(email):
            flash("Please enter a valid email address.", "error")
            return render_template("auth/register.html")

        # Validate field lengths against the professor's schema.
        if (
            len(first_name) > 100
            or len(last_name) > 100
            or len(email) > 150
            or len(building_number) > 50
            or len(street) > 100
            or len(city) > 100
            or len(state) > 100
            or len(phone_number) > 20
            or len(passport_number) > 20
            or len(passport_country) > 100
        ):
            flash("One or more fields exceed the allowed length.", "error")
            return render_template("auth/register.html")

        # Validate dates.
        dob = valid_date(date_of_birth)
        passport_expiry = valid_date(passport_expiration)

        if dob is None or passport_expiry is None:
            flash("Please enter valid dates.", "error")
            return render_template("auth/register.html")

        if dob >= date.today():
            flash("Date of birth must be in the past.", "error")
            return render_template("auth/register.html")

        if passport_expiry <= date.today():
            flash("Your passport must not be expired.", "error")
            return render_template("auth/register.html")

        # Validate password.
        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("auth/register.html")

        if password != confirm_password:
            flash("Your passwords do not match.", "error")
            return render_template("auth/register.html")

        customer_name = f"{first_name} {last_name}"
        password_hash = hash_password(password)

        db = get_db()

        try:
            # Insert into the professor's Customer table.
            db.execute(
                """
                INSERT INTO Customer (
                    email,
                    name,
                    password,
                    building_number,
                    street,
                    city,
                    state,
                    phone_number,
                    passport_number,
                    passport_expiration,
                    passport_country,
                    date_of_birth
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    email,
                    customer_name,
                    password_hash,
                    building_number,
                    street,
                    city,
                    state,
                    phone_number,
                    passport_number,
                    passport_expiry,
                    passport_country,
                    dob
                )
            )

            db.commit()

            flash(
                "Your Aurelia Airways customer account has been created. Please sign in.",
                "success"
            )

            return redirect(url_for("auth.login"))

        except Exception:
            db.rollback()
            flash(
                "Registration could not be completed. Please check your details and try again.",
                "error"
            )

    return render_template("auth/register.html")


# ---------------------------------------------------------
# CUSTOMER AND STAFF LOGIN
# ---------------------------------------------------------

@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        account_type = request.form.get(
            "account_type", "customer"
        ).strip().lower()

        identifier = request.form.get(
            "identifier",
            request.form.get("email", "")
        ).strip()

        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter your login details.", "error")
            return render_template("auth/login.html")

        password_hash = hash_password(password)
        db = get_db()

        if account_type == "customer":

            email = identifier.lower()

            if not valid_email(email):
                flash("Please enter a valid customer email address.", "error")
                return render_template("auth/login.html")

            user = db.execute(
                """
                SELECT email, name, password
                FROM Customer
                WHERE email = ? AND password = ?
                """,
                (email, password_hash)
            ).fetchone()

            if user is None:
                flash("Incorrect email or password.", "error")
                return render_template("auth/login.html")

            session.clear()
            session["customer_email"] = user["email"]
            session["user_name"] = user["name"]
            session["user_role"] = "customer"

            flash(
                f"Welcome back, {user['name']}!",
                "success"
            )

            return redirect(url_for("reviews.my_flights"))

        elif account_type == "staff":

            username = identifier

            user = db.execute(
                """
                SELECT username, first_name, last_name, password
                FROM Staff
                WHERE username = ? AND password = ?
                """,
                (username, password_hash)
            ).fetchone()

            if user is None:
                flash("Incorrect username or password.", "error")
                return render_template("auth/login.html")

            session.clear()
            session["staff_username"] = user["username"]
            session["user_name"] = (
                f"{user['first_name'] or ''} {user['last_name'] or ''}"
            ).strip()
            session["user_role"] = "staff"

            flash(
                f"Welcome back, {session['user_name']}!",
                "success"
            )

            return redirect(url_for("staff.dashboard"))

        else:
            flash("Please select a valid account type.", "error")
            return render_template("auth/login.html")

    return render_template("auth/login.html")


# ---------------------------------------------------------
# LOGOUT
# ---------------------------------------------------------

@auth_bp.route("/logout")
def logout():

    session.clear()

    flash(
        "You have been signed out successfully.",
        "success"
    )

    return redirect(url_for("home"))


# ---------------------------------------------------------
# STAFF REGISTRATION
# ---------------------------------------------------------

@auth_bp.route("/staff-register", methods=["GET", "POST"])
def staff_register():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()

        date_of_birth = request.form.get(
            "date_of_birth", ""
        ).strip()

        phone_number = request.form.get(
            "phone_number", ""
        ).strip()

        airline = request.form.get("airline", "").strip()

        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([
            username, first_name, last_name, email,
            date_of_birth, phone_number, airline,
            password, confirm_password
        ]):
            flash("Please complete all required fields.", "error")
            return render_template("auth/staff_register.html")

        if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", username):
            flash(
                "Username must contain 3–30 letters, numbers, or underscores.",
                "error"
            )
            return render_template("auth/staff_register.html")

        if not valid_email(email):
            flash("Please enter a valid email address.", "error")
            return render_template("auth/staff_register.html")

        if (
            len(first_name) > 100
            or len(last_name) > 100
            or len(email) > 150
            or len(phone_number) > 20
            or len(airline) > 100
        ):
            flash("One or more fields exceed the allowed length.", "error")
            return render_template("auth/staff_register.html")

        dob = valid_date(date_of_birth)

        if dob is None or dob >= date.today():
            flash("Please enter a valid date of birth in the past.", "error")
            return render_template("auth/staff_register.html")

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("auth/staff_register.html")

        if password != confirm_password:
            flash("Your passwords do not match.", "error")
            return render_template("auth/staff_register.html")

        password_hash = hash_password(password)
        db = get_db()

        try:
            # Confirm that the airline exists.
            airline_record = db.execute(
                """
                SELECT name
                FROM Airline
                WHERE name = ?
                """,
                (airline,)
            ).fetchone()

            if airline_record is None:
                db.rollback()
                flash(
                    "This airline is not registered in the system.",
                    "error"
                )
                return render_template("auth/staff_register.html")

            # Insert staff details into the Staff table.
            db.execute(
                """
                INSERT INTO Staff (
                    username,
                    password,
                    first_name,
                    last_name,
                    date_of_birth,
                    email,
                    airline_name
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    password_hash,
                    first_name,
                    last_name,
                    dob,
                    email,
                    airline
                )
            )

            # Store the staff phone number separately.
            db.execute(
                """
                INSERT INTO Staff_Phone (
                    username,
                    phone_number
                )
                VALUES (?, ?)
                """,
                (username, phone_number)
            )

            db.commit()

            flash(
                "Staff account created successfully. Please sign in.",
                "success"
            )

            return redirect(url_for("auth.login"))

        except Exception:
            db.rollback()
            flash(
                "Staff registration could not be completed. Check whether the username, email, or phone details are already registered.",
                "error"
            )

    return render_template("auth/staff_register.html")
