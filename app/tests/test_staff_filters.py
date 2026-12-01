import os
import sqlite3
import tempfile
import re
from datetime import datetime, timedelta

from app.reservation import create_app


def date_string(days_from_now):
    return (datetime.now() + timedelta(days=days_from_now)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def run_tests():
    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = os.path.join(temp_dir, "staff_test.sqlite3")

        app = create_app({
            "TESTING": True,
            "DATABASE": database_path,
            "SECRET_KEY": "temporary-test-secret"
        })

        db = sqlite3.connect(database_path)
        db.execute("PRAGMA foreign_keys = ON")

        # Test accounts
        db.execute("""
            INSERT INTO users
                (first_name, last_name, email, password_hash, role, airline)
            VALUES
                ('Test', 'Staff', 'staff@test.com', 'test-hash',
                 'staff', 'Aurelia Airways')
        """)

        db.execute("""
            INSERT INTO users
                (first_name, last_name, email, password_hash, role)
            VALUES
                ('Test', 'Customer', 'customer@test.com',
                 'test-hash', 'customer')
        """)

        # Flights: one completed past flight, one future arrival,
        # one cancelled flight, and one flight from another airline.
        flights = [
            (
                "Aurelia Airways", "PAST100",
                date_string(-20), "JFK", "LAX",
                date_string(-20)[:-8] + "12:00:00",
                "completed", 100
            ),
            (
                "Aurelia Airways", "FUTURE101",
                date_string(10), "JFK", "LAX",
                date_string(10), "completed", 100
            ),
            (
                "Aurelia Airways", "CANCEL102",
                date_string(-30), "JFK", "LAX",
                date_string(-30), "cancelled", 100
            ),
            (
                "Other Airline", "OTHER103",
                date_string(-15), "JFK", "LAX",
                date_string(-15), "completed", 100
            ),
        ]

        for flight in flights:
            db.execute("""
                INSERT INTO flights (
                    airline_name, flight_number, dep_datetime,
                    dep_airport, arr_airport, arr_datetime,
                    status, base_price
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, flight)

        # Three recent Aurelia purchases and one old Aurelia purchase.
        tickets = [
            ("TICK-PAST", "Aurelia Airways", "PAST100",
             date_string(-20), "customer@test.com", 100,
             date_string(-10)),
            ("TICK-FUTURE", "Aurelia Airways", "FUTURE101",
             date_string(10), "customer@test.com", 100,
             date_string(-5)),
            ("TICK-CANCEL", "Aurelia Airways", "CANCEL102",
             date_string(-30), "customer@test.com", 100,
             date_string(-4)),
            ("TICK-OLD", "Aurelia Airways", "PAST100",
             date_string(-20), "customer@test.com", 100,
             date_string(-500)),
            ("TICK-OTHER", "Other Airline", "OTHER103",
             date_string(-15), "customer@test.com", 100,
             date_string(-3)),
        ]

        for ticket in tickets:
            db.execute("""
                INSERT INTO tickets (
                    ticket_id, airline_name, flight_number,
                    dep_datetime, customer_email, sold_price,
                    purchased_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, ticket)

        db.commit()
        db.close()

        client = app.test_client()

        with client.session_transaction() as session:
            session["user_id"] = 1

        # Test frequent customers
        response = client.get("/staff/frequent-customers")
        frequent_html = response.get_data(as_text=True)

        assert response.status_code == 200, (
            f"Frequent customers page returned {response.status_code}"
        )
        assert "customer@test.com" in frequent_html
        assert re.search(
            r"<h2>\s*3\s*</h2>\s*<p>Tickets purchased",
            frequent_html
        ), "Expected exactly 3 recent Aurelia purchases."

        print("PASS: Frequent customers counts 3 recent Aurelia purchases.")
        print("PASS: The purchase older than one year is excluded.")
        print("PASS: Other-airline purchases are excluded.")

        # Test completed customer flight history
        response = client.get(
            "/staff/customer-flights?email=customer%40test.com"
        )
        history_html = response.get_data(as_text=True)

        assert response.status_code == 200, (
            f"Customer flight history returned {response.status_code}"
        )
        assert "TICK-PAST" in history_html
        assert "TICK-FUTURE" not in history_html
        assert "TICK-CANCEL" not in history_html
        assert "TICK-OLD" in history_html
        assert "TICK-OTHER" not in history_html

        print("PASS: Completed past flight appears in customer history.")
        print("PASS: Future, cancelled, and other-airline flights are excluded.")
        print("PASS: Older completed-flight ticket remains in full flight history.")

        # Test guest access
        guest_client = app.test_client()
        guest_response = guest_client.get("/staff/frequent-customers")

        assert guest_response.status_code == 302
        print("PASS: Guest access is redirected to login.")

        print("\nALL STAFF FILTER TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
