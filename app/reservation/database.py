import pymysql

from flask import current_app, g
from pymysql.cursors import DictCursor


class MySQLRow(dict):
    """Support both named and positional column access."""

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class MySQLResult:
    """Provide a simple result interface for existing Flask routes."""

    def __init__(self, cursor):
        self.cursor = cursor

    def fetchone(self):
        row = self.cursor.fetchone()
        return MySQLRow(row) if row is not None else None

    def fetchall(self):
        return [MySQLRow(row) for row in self.cursor.fetchall()]

    @property
    def rowcount(self):
        return self.cursor.rowcount

    @property
    def lastrowid(self):
        return self.cursor.lastrowid

    def close(self):
        self.cursor.close()


class MySQLConnection:
    """Compatibility wrapper for the existing db.execute() pattern."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, parameters=None):
        # MySQL uses %s placeholders instead of SQLite's ? placeholders.
        query = query.replace("?", "%s")

        cursor = self.connection.cursor()
        cursor.execute(query, parameters or ())
        return MySQLResult(cursor)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def get_db():
    """Get the MySQL connection for the current Flask request."""

    if "db" not in g:
        connection = pymysql.connect(
            host=current_app.config["MYSQL_HOST"],
            port=current_app.config["MYSQL_PORT"],
            user=current_app.config["MYSQL_USER"],
            password=current_app.config["MYSQL_PASSWORD"],
            database=current_app.config["MYSQL_DATABASE"],
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False
        )

        g.db = MySQLConnection(connection)

    return g.db


def close_db(error=None):
    """Close the request's MySQL connection."""

    db = g.pop("db", None)

    if db is not None:
        db.close()


def init_db(app):
    """Configure and verify the existing MySQL database."""

    app.config.setdefault(
        "MYSQL_HOST",
        __import__("os").environ.get("MYSQL_HOST", "db")
    )
    app.config.setdefault(
        "MYSQL_PORT",
        int(__import__("os").environ.get("MYSQL_PORT", "3306"))
    )
    app.config.setdefault(
        "MYSQL_DATABASE",
        __import__("os").environ.get("MYSQL_DATABASE", "airline_reservation")
    )
    app.config.setdefault(
        "MYSQL_USER",
        __import__("os").environ.get("MYSQL_USER", "airline_app")
    )
    app.config.setdefault(
        "MYSQL_PASSWORD",
        __import__("os").environ.get("MYSQL_PASSWORD", "")
    )

    # Verify connectivity without creating or changing any tables.
    connection = pymysql.connect(
        host=app.config["MYSQL_HOST"],
        port=app.config["MYSQL_PORT"],
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        database=app.config["MYSQL_DATABASE"],
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False
    )

    connection.close()

    app.teardown_appcontext(close_db)
