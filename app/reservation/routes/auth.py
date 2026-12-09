"""Use cases: Home page / Customer / Airline Staff
Register, Login, Logout"""
import re
import functools
import hashlib
from datetime import date

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
)

from ..sql import query, execute



bp = Blueprint("auth", __name__)

def md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()

@bp.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Other Customer attributes from the project description.
        phone_number = request.form.get("phone_number", "").strip()
        date_of_birth = request.form.get("date_of_birth", "").strip()
        building_number = request.form.get("building_number", "").strip()
        street = request.form.get("street", "").strip()
        city = request.form.get("city", "").strip()
        state = request.form.get("state", "").strip()
        passport_number = request.form.get("passport_number", "").strip()
        passport_country = request.form.get("passport_country", "").strip()
        passport_expiration = request.form.get("passport_expiration", "").strip()

        # Required-field validation.
        if not all([
            first_name, last_name, email, password, confirm_password,
            phone_number, date_of_birth, building_number, street, city,
            state, passport_number, passport_country, passport_expiration
        ]):
            flash("Please complete all fields.", "error")
            return render_template("auth/register.html")

        # Basic email validation.
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Please enter a valid email address.", "error")
            return render_template("auth/register.html")

        # Lengths match the Customer column sizes (name is first + last).
        if (
            len(f"{first_name} {last_name}") > 100
            or len(email) > 150
            or len(building_number) > 50
            or len(street) > 100
            or len(city) > 100
            or len(state) > 100
            or len(passport_number) > 20
            or len(passport_country) > 100
        ):
            flash("One or more fields exceed the allowed length.", "error")
            return render_template("auth/register.html")

        if not re.fullmatch(r"[0-9+\-() ]{7,20}", phone_number):
            flash("Please enter a valid phone number.", "error")
            return render_template("auth/register.html")

        try:
            birth = date.fromisoformat(date_of_birth)
            passport_expires = date.fromisoformat(passport_expiration)
        except ValueError:
            flash("Please enter valid dates.", "error")
            return render_template("auth/register.html")

        if birth >= date.today():
            flash("Date of birth must be in the past.", "error")
            return render_template("auth/register.html")

        if passport_expires <= date.today():
            flash("Your passport has expired.", "error")
            return render_template("auth/register.html")

        if len(password) < 8:
            flash("Your password must contain at least 8 characters.", "error")
            return render_template("auth/register.html")

        if password != confirm_password:
            flash("Your passwords do not match.", "error")
            return render_template("auth/register.html")

        # Customer.email is the primary key, so check it is not taken.
        existing = query(
            "SELECT email FROM Customer WHERE email = %s",
            (email,),
            one=True
        )

        if existing is not None:
            flash(
                "An account with this email address already exists.",
                "error"
            )
            return render_template("auth/register.html")

        # Customer has a single name column; the password is stored as MD5.
        execute(
            """
            INSERT INTO Customer
            (email, name, password, building_number, street, city, state,
             phone_number, passport_number, passport_expiration,
             passport_country, date_of_birth)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                email,
                f"{first_name} {last_name}",
                md5(password),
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
        )

        flash(
            "Your Aurelia Airways account has been created. Please sign in.",
            "success"
        )

        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter your email and password.", "error")
            return render_template("auth/login.html")

        user = query(
            "SELECT email, name FROM Customer WHERE email = %s AND password = %s",
            (email, md5(password)),
            one=True
        )

        if user is None:
            flash("Incorrect email or password.", "error")
            return render_template("auth/login.html")

        # Start a new authenticated session.
        session.clear()
        session["user_type"] = "customer"
        session["username"] = user["email"]

        flash(
            f"Welcome back, {user['name']}!",
            "success"
        )

        return redirect(url_for("customer.home"))

    return render_template("auth/login.html")


@bp.route("/staff/login", methods=["GET", "POST"])
def staff_login():
    """Airline staff log in with their username (not email)."""

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter your username and password.", "error")
            return render_template("auth/staff_login.html")

        staff = query(
            """
            SELECT username, first_name, airline_name
            FROM Staff
            WHERE username = %s AND password = %s
            """,
            (username, md5(password)),
            one=True
        )

        if staff is None:
            flash("Incorrect username or password.", "error")
            return render_template("auth/staff_login.html")

        # Start a new authenticated session.
        session.clear()
        session["user_type"] = "staff"
        session["username"] = staff["username"]
        session["airline_name"] = staff["airline_name"]

        flash(
            f"Welcome back, {staff['first_name'] or staff['username']}!",
            "success"
        )

        return redirect(url_for("staff.home"))

    return render_template("auth/staff_login.html")


def customer_required(view):
    """Allow only logged-in customers. Re-checks the database every time, so a
    faked cookie or a deleted account cannot get through."""
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("user_type") != "customer":
            flash("Please log in as a customer to use that page.", "error")
            return redirect(url_for("auth.login"))
        row = query("SELECT email FROM Customer WHERE email = %s",
                    (session.get("username"),), one=True)
        if row is None:
            session.clear()
            flash("Please log in again.", "error")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def staff_required(view):
    """Allow only logged-in airline staff, and refresh which airline they
    work for straight from the database on every request."""
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("user_type") != "staff":
            flash("Please log in as airline staff to use that page.", "error")
            return redirect(url_for("auth.staff_login"))
        row = query("SELECT airline_name FROM Staff WHERE username = %s",
                    (session.get("username"),), one=True)
        if row is None:
            session.clear()
            flash("Please log in again.", "error")
            return redirect(url_for("auth.staff_login"))
        session["airline_name"] = row["airline_name"]
        return view(*args, **kwargs)
    return wrapped


@bp.route("/staff-register", methods=["GET", "POST"])
@staff_required
def staff_register():
    """A logged-in staff member adds a new staff account for their own airline.
    Not public, so customers and guests cannot create staff accounts."""

    # The new staff works for the same airline as the staff adding them.
    airline = session["airline_name"]

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        date_of_birth = request.form.get("date_of_birth", "").strip()
        phone_number = request.form.get("phone_number", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([
            username, first_name, last_name, date_of_birth, email,
            password, confirm_password
        ]):
            flash("Please complete all fields.", "error")
            return render_template("auth/staff_register.html")

        if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", username):
            flash(
                "Username must contain 3–30 letters, numbers, or underscores.",
                "error"
            )
            return render_template("auth/staff_register.html")

        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Please enter a valid email address.", "error")
            return render_template("auth/staff_register.html")

        # Lengths match the Staff / Staff_Phone column sizes.
        if (
            len(first_name) > 100
            or len(last_name) > 100
            or len(email) > 150
            or len(phone_number) > 20
        ):
            flash("One or more fields exceed the allowed length.", "error")
            return render_template("auth/staff_register.html")

        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_of_birth):
            flash("Please enter a valid date of birth.", "error")
            return render_template("auth/staff_register.html")

        if phone_number and not re.fullmatch(r"[0-9+\-() ]{7,20}", phone_number):
            flash("Please enter a valid phone number.", "error")
            return render_template("auth/staff_register.html")

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("auth/staff_register.html")

        if password != confirm_password:
            flash("Your passwords do not match.", "error")
            return render_template("auth/staff_register.html")

        # Staff.username is the primary key, so check it is not taken.
        existing = query(
            "SELECT username FROM Staff WHERE username = %s",
            (username,),
            one=True
        )

        if existing is not None:
            flash("This username is already registered.", "error")
            return render_template("auth/staff_register.html")

        execute(
            """
            INSERT INTO Staff
            (username, password, first_name, last_name,
             date_of_birth, email, airline_name)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                username,
                md5(password),
                first_name,
                last_name,
                date_of_birth,
                email,
                airline
            )
        )

        # Phone is optional; Staff_Phone allows more than one per staff.
        if phone_number:
            execute(
                "INSERT INTO Staff_Phone (username, phone_number) VALUES (%s, %s)",
                (username, phone_number)
            )

        flash(
            f"Staff account {username} created for {airline}.",
            "success"
        )

        return redirect(url_for("staff.home"))

    return render_template("auth/staff_register.html")


@bp.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out successfully.", "success")
    return redirect(url_for("auth.login"))
