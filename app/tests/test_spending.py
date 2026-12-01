import os
import sqlite3
import tempfile
from datetime import date, datetime, timedelta

from app.reservation import create_app


def run_tests():
    today = date.today()

    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = os.path.join(temp_dir, "spending_test.sqlite3")

        app = create_app({
            "TESTING": True,
            "DATABASE": database_path,
            "SECRET_KEY": "temporary-test-secret"
        })

        db = sqlite3.connect(database_path)
        db.execute("PRAGMA foreign_keys = ON")

        # Create a customer and a staff account.
        customer_id = db.execute("""
            INSERT INTO users
                (first_name, last_name, email, password_hash, role)
            VALUES
                ('Test', 'Customer', 'customer@test.com',
                 'test-hash', 'customer')
        """).lastrowid

        staff_id = db.execute("""
            INSERT INTO users
                (first_name, last_name, email, password_hash, role, airline)
            VALUES
                ('Test', 'Staff', 'staff@test.com',
                 'test-hash', 'staff', 'Aurelia Airways')
        """).lastrowid

        purchases = [
            ("SPEND-1", today - timedelta(days=10), 125.00),
            ("SPEND-2", today - timedelta(days=40), 175.00),
            ("SPEND-OLD", today - timedelta(days=400), 500.00),
        ]

        for index, (ticket_id, purchase_date, price) in enumerate(purchases):
            departure = datetime.combine(
                purchase_date, datetime.min.time()
            ).strftime("%Y-%m-%d %H:%M:%S")

            arrival = (
                datetime.combine(purchase_date, datetime.min.time())
                + timedelta(hours=5)
            ).strftime("%Y-%m-%d %H:%M:%S")

            flight_number = f"TEST{index + 1}"

            db.execute("""
                INSERT INTO flights (
                    airline_name, flight_number, dep_datetime,
                    dep_airport, arr_airport, arr_datetime,
                    status, base_price
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                "Aurelia Airways", flight_number, departure,
                "JFK", "LAX", arrival, "completed", price
            ))

            db.execute("""
                INSERT INTO tickets (
                    ticket_id, airline_name, flight_number,
                    dep_datetime, customer_email, sold_price,
                    purchased_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                ticket_id, "Aurelia Airways", flight_number,
                departure, "customer@test.com", price,
                purchase_date.isoformat() + " 12:00:00"
            ))

        db.commit()
        db.close()

        # Customer session
        client = app.test_client()

        with client.session_transaction() as session:
            session["user_id"] = customer_id

        # Test default annual spending.
        response = client.get("/spending/")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Your Last 12 Months" in html
        assert "$300.00" in html, (
            "Annual spending should include $125 + $175 only."
        )
        assert "Last Six Months" in html
        print("PASS: Annual spending excludes the purchase older than one year.")

        # Test six-month monthly breakdown.
        assert html.count("<tr>") >= 8, (
            "Expected six monthly rows plus the table header and total."
        )
        assert "AMOUNT SPENT" in html
        print("PASS: Six-month monthly breakdown is displayed.")

        # Test custom date range.
        start_date = (today - timedelta(days=60)).isoformat()
        end_date = today.isoformat()

        response = client.get(
            f"/spending/?start_date={start_date}&end_date={end_date}"
        )
        custom_html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Your Custom Spending Report" in custom_html
        assert "$300.00" in custom_html
        assert "Spending by Month" in custom_html
        print("PASS: Custom date range calculates the correct total.")

        # Test invalid date range.
        response = client.get(
            f"/spending/?start_date={today.isoformat()}"
            f"&end_date={(today - timedelta(days=10)).isoformat()}"
        )
        invalid_html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "start date cannot be later than" in invalid_html.lower()
        print("PASS: Reversed date ranges are rejected.")

        # Test guest access.
        guest_client = app.test_client()
        response = guest_client.get("/spending/")
        assert response.status_code == 302
        print("PASS: Guest access is redirected to login.")

        # Test staff access.
        staff_client = app.test_client()

        with staff_client.session_transaction() as session:
            session["user_id"] = staff_id

        response = staff_client.get("/spending/")
        assert response.status_code == 302
        print("PASS: Staff cannot access the customer spending dashboard.")

        print("\nALL SPENDING TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
