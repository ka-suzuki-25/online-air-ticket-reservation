import sqlite3

import pytest
from werkzeug.security import check_password_hash

from app.reservation import create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    database_path = tmp_path / "auth_test.sqlite3"

    monkeypatch.delenv("STAFF_INVITE_CODE", raising=False)

    application = create_app({
        "TESTING": True,
        "DATABASE": str(database_path),
        "SECRET_KEY": "temporary-auth-test-secret"
    })

    application.config["TEST_DATABASE"] = str(database_path)

    return application


@pytest.fixture
def client(app):
    return app.test_client()


def register_customer(client, email="customer@test.com"):
    return client.post("/register", data={
        "first_name": "Test",
        "last_name": "Customer",
        "email": email,
        "password": "SecurePass123",
        "confirm_password": "SecurePass123"
    })


def test_customer_registration_and_password_hashing(app, client):
    response = register_customer(client)

    assert response.status_code == 302
    assert "/login" in response.location

    db = sqlite3.connect(app.config["TEST_DATABASE"])
    user = db.execute(
        "SELECT email, password_hash, role FROM users WHERE email = ?",
        ("customer@test.com",)
    ).fetchone()
    db.close()

    assert user is not None
    assert user[0] == "customer@test.com"
    assert user[1] != "SecurePass123"
    assert check_password_hash(user[1], "SecurePass123")
    assert user[2] == "customer"


def test_duplicate_customer_email_is_rejected(client):
    register_customer(client)

    response = register_customer(client, "CUSTOMER@test.com")

    assert response.status_code == 200
    assert b"already exists" in response.data.lower()


def test_valid_login_creates_customer_session(client):
    register_customer(client)

    response = client.post("/login", data={
        "email": "customer@test.com",
        "password": "SecurePass123"
    })

    assert response.status_code == 302
    assert response.location.endswith("/reviews/my-flights")

    with client.session_transaction() as session:
        assert session["user_id"] is not None
        assert session["user_name"] == "Test"
        assert session["user_role"] == "customer"


def test_invalid_login_is_rejected(client):
    register_customer(client)

    response = client.post("/login", data={
        "email": "customer@test.com",
        "password": "WrongPassword123"
    })

    assert response.status_code == 200
    assert b"Incorrect email or password" in response.data

    with client.session_transaction() as session:
        assert "user_id" not in session


def test_staff_registration_requires_valid_invitation_code(
    app, client, monkeypatch
):
    monkeypatch.setenv("STAFF_INVITE_CODE", "valid-staff-code")

    staff_data = {
        "username": "teststaff",
        "first_name": "Test",
        "last_name": "Staff",
        "email": "staff@test.com",
        "airline": "Aurelia Airways",
        "password": "SecurePass123",
        "confirm_password": "SecurePass123",
        "invitation_code": "wrong-code"
    }

    response = client.post("/staff-register", data=staff_data)

    assert response.status_code == 200
    assert b"Invalid staff invitation code" in response.data

    db = sqlite3.connect(app.config["TEST_DATABASE"])
    user = db.execute(
        "SELECT id FROM users WHERE email = ?",
        ("staff@test.com",)
    ).fetchone()
    db.close()

    assert user is None


def test_staff_registration_and_logout(app, client, monkeypatch):
    monkeypatch.setenv("STAFF_INVITE_CODE", "valid-staff-code")

    staff_data = {
        "username": "teststaff",
        "first_name": "Test",
        "last_name": "Staff",
        "email": "staff@test.com",
        "airline": "Aurelia Airways",
        "password": "SecurePass123",
        "confirm_password": "SecurePass123",
        "invitation_code": "valid-staff-code"
    }

    response = client.post("/staff-register", data=staff_data)

    assert response.status_code == 302
    assert "/login" in response.location

    db = sqlite3.connect(app.config["TEST_DATABASE"])
    user = db.execute(
        "SELECT password_hash, role, airline FROM users WHERE email = ?",
        ("staff@test.com",)
    ).fetchone()
    db.close()

    assert user is not None
    assert user[1] == "staff"
    assert user[2] == "Aurelia Airways"
    assert check_password_hash(user[0], "SecurePass123")

    response = client.post("/login", data={
        "email": "staff@test.com",
        "password": "SecurePass123"
    })

    assert response.status_code == 302

    with client.session_transaction() as session:
        assert session["user_role"] == "staff"

    response = client.get("/logout")

    assert response.status_code == 302

    with client.session_transaction() as session:
        assert "user_id" not in session
        assert "user_role" not in session
