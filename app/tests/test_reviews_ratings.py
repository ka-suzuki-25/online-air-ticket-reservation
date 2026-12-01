import sqlite3
from datetime import datetime, timedelta

import pytest

from app.reservation import create_app


@pytest.fixture
def app(tmp_path):
    database_path = tmp_path / "reviews_ratings_test.sqlite3"

    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "reviews-test-secret",
        "DATABASE": str(database_path),
    })

    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys = ON")

    users = [
        ("customer1", "Test", "Customer", "customer@example.com",
         "unused", "customer", None),
        ("customer2", "Second", "Customer", "second@example.com",
         "unused", "customer", None),
        ("staff1", "Test", "Staff", "staff@example.com",
         "unused", "staff", "Test Airways"),
    ]

    connection.executemany("""
        INSERT INTO users (
            username, first_name, last_name, email,
            password_hash, role, airline
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, users)

    connection.commit()
    connection.close()

    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login_as(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def add_past_flight(app, airline="Test Airways", number="TA101"):
    departure = (
        datetime.now() - timedelta(days=3)
    ).replace(microsecond=0)

    arrival = departure + timedelta(hours=5)

    dep_value = departure.strftime("%Y-%m-%d %H:%M:%S")
    arr_value = arrival.strftime("%Y-%m-%d %H:%M:%S")

    connection = sqlite3.connect(app.config["DATABASE"])
    connection.execute("""
        INSERT INTO flights (
            airline_name, flight_number, dep_datetime,
            dep_airport, arr_airport, arr_datetime,
            airplane_id, status, base_price
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        airline, number, dep_value,
        "JFK", "LAX", arr_value,
        None, "completed", 200.00
    ))

    connection.commit()
    connection.close()

    return dep_value


def add_ticket(app, departure, email="customer@example.com"):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.execute("""
        INSERT INTO tickets (
            ticket_id, airline_name, flight_number,
            dep_datetime, customer_email, sold_price
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        f"TICKET-{email}",
        "Test Airways",
        "TA101",
        departure,
        email,
        200.00
    ))
    connection.commit()
    connection.close()


def test_customer_can_submit_review(app, client):
    departure = add_past_flight(app)
    add_ticket(app, departure)
    login_as(client, 1)

    response = client.post("/reviews/submit", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
        "rating": "5",
        "comment": "Excellent flight and service.",
    })

    assert response.status_code == 302

    connection = sqlite3.connect(app.config["DATABASE"])
    review = connection.execute("""
        SELECT rating, comment
        FROM reviews
        WHERE customer_email = ?
    """, ("customer@example.com",)).fetchone()
    connection.close()

    assert review == (5, "Excellent flight and service.")


def test_customer_cannot_submit_duplicate_review(app, client):
    departure = add_past_flight(app)
    add_ticket(app, departure)
    login_as(client, 1)

    data = {
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
        "rating": "4",
        "comment": "Good flight.",
    }

    client.post("/reviews/submit", data=data)
    response = client.post("/reviews/submit", data=data)

    assert response.status_code == 302

    connection = sqlite3.connect(app.config["DATABASE"])
    count = connection.execute(
        "SELECT COUNT(*) FROM reviews"
    ).fetchone()[0]
    connection.close()

    assert count == 1


def test_customer_cannot_review_flight_without_ticket(app, client):
    departure = add_past_flight(app)
    login_as(client, 1)

    response = client.post("/reviews/submit", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
        "rating": "5",
        "comment": "I did not purchase this flight.",
    })

    assert response.status_code == 302

    connection = sqlite3.connect(app.config["DATABASE"])
    count = connection.execute(
        "SELECT COUNT(*) FROM reviews"
    ).fetchone()[0]
    connection.close()

    assert count == 0


def test_staff_can_view_airline_flight_ratings_and_comments(app, client):
    departure = add_past_flight(app)

    connection = sqlite3.connect(app.config["DATABASE"])

    connection.executemany("""
        INSERT INTO reviews (
            customer_email, airline_name, flight_number,
            dep_datetime, rating, comment
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, [
        (
            "customer@example.com", "Test Airways",
            "TA101", departure, 5, "Excellent service."
        ),
        (
            "second@example.com", "Test Airways",
            "TA101", departure, 4, "Comfortable journey."
        ),
    ])

    connection.commit()
    connection.close()

    login_as(client, 3)

    response = client.get("/staff/ratings")

    assert response.status_code == 200
    assert b"Excellent service." in response.data
    assert b"Comfortable journey." in response.data
    assert b"4.5" in response.data


def test_guest_cannot_view_flight_ratings(client):
    response = client.get("/staff/ratings")

    assert response.status_code == 302
    assert "/login" in response.location


def add_future_ticket(app, ticket_id, email, departure_hours):
    departure = (
        datetime.now() + timedelta(hours=departure_hours)
    ).replace(microsecond=0)

    dep_value = departure.strftime("%Y-%m-%d %H:%M:%S")
    arr_value = (departure + timedelta(hours=5)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    connection = sqlite3.connect(app.config["DATABASE"])

    connection.execute("""
        INSERT INTO flights (
            airline_name, flight_number, dep_datetime,
            dep_airport, arr_airport, arr_datetime,
            airplane_id, status, base_price
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        "Test Airways", "CANCEL101", dep_value,
        "JFK", "LAX", arr_value,
        None, "upcoming", 200.00
    ))

    connection.execute("""
        INSERT INTO tickets (
            ticket_id, airline_name, flight_number,
            dep_datetime, customer_email, sold_price
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        ticket_id, "Test Airways", "CANCEL101",
        dep_value, email, 200.00
    ))

    connection.commit()
    connection.close()

    return dep_value


def test_customer_can_cancel_ticket_more_than_24_hours_before_departure(
    app, client
):
    add_future_ticket(
        app, "CANCEL-OK", "customer@example.com", 48
    )
    login_as(client, 1)

    response = client.post("/reviews/cancel-ticket", data={
        "ticket_id": "CANCEL-OK"
    })

    assert response.status_code == 302

    connection = sqlite3.connect(app.config["DATABASE"])
    remaining = connection.execute(
        "SELECT COUNT(*) FROM tickets WHERE ticket_id = ?",
        ("CANCEL-OK",)
    ).fetchone()[0]
    connection.close()

    assert remaining == 0


def test_customer_cannot_cancel_within_24_hours_of_departure(
    app, client
):
    add_future_ticket(
        app, "CANCEL-TOO-LATE", "customer@example.com", 12
    )
    login_as(client, 1)

    response = client.post("/reviews/cancel-ticket", data={
        "ticket_id": "CANCEL-TOO-LATE"
    })

    assert response.status_code == 302

    connection = sqlite3.connect(app.config["DATABASE"])
    remaining = connection.execute(
        "SELECT COUNT(*) FROM tickets WHERE ticket_id = ?",
        ("CANCEL-TOO-LATE",)
    ).fetchone()[0]
    connection.close()

    assert remaining == 1


def test_customer_cannot_cancel_another_customers_ticket(app, client):
    add_future_ticket(
        app, "OTHER-CUSTOMER-TICKET", "second@example.com", 48
    )
    login_as(client, 1)

    response = client.post("/reviews/cancel-ticket", data={
        "ticket_id": "OTHER-CUSTOMER-TICKET"
    })

    assert response.status_code == 302

    connection = sqlite3.connect(app.config["DATABASE"])
    remaining = connection.execute(
        "SELECT COUNT(*) FROM tickets WHERE ticket_id = ?",
        ("OTHER-CUSTOMER-TICKET",)
    ).fetchone()[0]
    connection.close()

    assert remaining == 1
