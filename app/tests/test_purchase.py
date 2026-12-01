import sqlite3
from datetime import datetime, timedelta

import pytest

from app.reservation import create_app


@pytest.fixture
def app(tmp_path):
    database_path = tmp_path / "purchase_test.sqlite3"

    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "purchase-test-secret",
        "DATABASE": str(database_path),
    })

    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys = ON")

    # Create a customer and a staff account.
    connection.execute("""
        INSERT INTO users (
            username, first_name, last_name, email,
            password_hash, role, airline
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "customer1", "Test", "Customer",
        "customer@example.com", "unused-hash", "customer", None
    ))

    connection.execute("""
        INSERT INTO users (
            username, first_name, last_name, email,
            password_hash, role, airline
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "staff1", "Test", "Staff",
        "staff@example.com", "unused-hash", "staff", "Test Airways"
    ))

    # Create airports and an airplane.
    connection.executemany("""
        INSERT INTO airports (
            airport_code, airport_name, airport_city, airport_country
        )
        VALUES (?, ?, ?, ?)
    """, [
        ("JFK", "John F. Kennedy International Airport", "New York", "USA"),
        ("LAX", "Los Angeles International Airport", "Los Angeles", "USA"),
    ])

    connection.execute("""
        INSERT INTO airplanes (airline_name, airplane_id, capacity)
        VALUES (?, ?, ?)
    """, ("Test Airways", "A001", 5))

    connection.commit()
    connection.close()

    return application


@pytest.fixture
def client(app):
    return app.test_client()


def create_flight(app, status="upcoming", departure_days=10,
                  airplane_id="A001", capacity=5):
    database_path = app.config["DATABASE"]
    departure = (
        datetime.now() + timedelta(days=departure_days)
    ).strftime("%Y-%m-%d %H:%M:%S")

    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys = ON")

    if airplane_id is not None and airplane_id != "MISSING":
        connection.execute("""
            INSERT OR IGNORE INTO airplanes (
                airline_name, airplane_id, capacity
            )
            VALUES (?, ?, ?)
        """, ("Test Airways", airplane_id, capacity))

    connection.execute("""
        INSERT INTO flights (
            airline_name, flight_number, dep_datetime,
            dep_airport, arr_airport, arr_datetime,
            airplane_id, status, base_price
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        "Test Airways", "TA101", departure,
        "JFK", "LAX",
        (datetime.now() + timedelta(days=departure_days, hours=6))
        .strftime("%Y-%m-%d %H:%M:%S"),
        airplane_id, status, 200.00
    ))

    connection.commit()
    connection.close()

    return departure


def login_as(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def add_existing_tickets(app, departure, count):
    connection = sqlite3.connect(app.config["DATABASE"])

    for number in range(count):
        connection.execute("""
            INSERT INTO tickets (
                ticket_id, airline_name, flight_number,
                dep_datetime, customer_email, sold_price
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            f"EXISTING-{number}",
            "Test Airways",
            "TA101",
            departure,
            "customer@example.com",
            200.00
        ))

    connection.commit()
    connection.close()


def get_ticket_prices(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    rows = connection.execute("""
        SELECT sold_price FROM tickets ORDER BY ticket_id
    """).fetchall()
    connection.close()
    return [row[0] for row in rows]


def test_customer_can_purchase_ticket(app, client):
    departure = create_flight(app)
    login_as(client, 1)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    assert len(get_ticket_prices(app)) == 1
    assert get_ticket_prices(app)[0] == 200.00


def test_surcharge_applies_at_sixty_percent_capacity(app, client):
    departure = create_flight(app)
    add_existing_tickets(app, departure, 3)
    login_as(client, 1)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    prices = get_ticket_prices(app)
    assert len(prices) == 4
    assert 250.00 in prices


def test_fully_booked_flight_rejects_purchase(app, client):
    departure = create_flight(app)
    add_existing_tickets(app, departure, 5)
    login_as(client, 1)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    assert len(get_ticket_prices(app)) == 5


def test_guest_cannot_purchase_ticket(app, client):
    departure = create_flight(app)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    assert len(get_ticket_prices(app)) == 0


def test_staff_cannot_purchase_ticket(app, client):
    departure = create_flight(app)
    login_as(client, 2)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    assert len(get_ticket_prices(app)) == 0


def test_cancelled_flight_rejects_purchase(app, client):
    departure = create_flight(app, status="cancelled")
    login_as(client, 1)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    assert len(get_ticket_prices(app)) == 0


def test_past_flight_rejects_purchase(app, client):
    departure = create_flight(app, departure_days=-2)
    login_as(client, 1)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    assert len(get_ticket_prices(app)) == 0


def test_flight_without_airplane_rejects_purchase(app, client):
    departure = create_flight(app, airplane_id=None)
    login_as(client, 1)

    response = client.post("/flights/purchase", data={
        "airline_name": "Test Airways",
        "flight_number": "TA101",
        "dep_datetime": departure,
    })

    assert response.status_code == 302
    assert len(get_ticket_prices(app)) == 0
