# Online Air Ticket Reservation

A web app for searching and booking flights and for managing an airline's flights, built with Flask and MySQL.
Course project for NYU CS-GY 6083 (Principles of Database Systems).

- **Public visitors** search future flights and check flight status.
- **Customers** buy and cancel tickets, rate past flights and track their spending.
- **Airline staff** manage their airline's flights, airplanes and airports, and view sales reports.

## Tech stack

- Python 3.12 / Flask 3 / Jinja2
- MySQL, accessed with PyMySQL (hand-written SQL, no ORM)
- Docker Compose

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- MySQL, in one of two ways:
  - **Option A:** a MySQL server on your computer. The team uses [MAMP](https://www.mamp.info/).
  - **Option B:** MySQL in Docker. Nothing else to install.

## Getting started

### Option A: MySQL on your computer (MAMP)

1. Clone the repository.

   ```bash
   git clone https://github.com/ka-suzuki-25/online-air-ticket-reservation.git
   cd online-air-ticket-reservation
   ```

2. In MySQL, create a database and run `app/reservation/schema.sql` to create the tables,
   then `app/reservation/sample_data.sql` to load the sample data.

3. Create a `.env` file in the repository root by copying the provided example:

   ```bash
   cp .env.example .env
   ```

4. Start the app.

   ```bash
   docker compose up --build
   ```

### Option B: MySQL in Docker

Both the app and MySQL run in Docker, so you don't need MAMP, phpMyAdmin or a local MySQL install.

1. Clone the repository (same as Option A).

2. Create a `.env` file in the repository root with these values:

   ```
   MYSQL_HOST=db
   MYSQL_PORT=3306
   MYSQL_USER=airuser
   MYSQL_PASSWORD=airpass
   MYSQL_DATABASE=airticket
   SECRET_KEY=change-me
   ```

3. Turn on the MySQL container by copying the provided file to `docker-compose.override.yml`.
   Docker Compose reads this file automatically, and Git ignores it.

   ```bash
   cp docker-compose.mysql.yml docker-compose.override.yml      # macOS / Linux
   copy docker-compose.mysql.yml docker-compose.override.yml    # Windows
   ```

4. Start the app and MySQL.

   ```bash
   docker compose up -d --build
   ```

5. Wait a few seconds for MySQL to start, then create the tables and load the sample data.
   If you see "Can't connect", MySQL is still starting; wait and run it again.

   ```bash
   docker compose exec -T db mysql -uairuser -pairpass airticket < app/reservation/schema.sql
   docker compose exec -T db mysql -uairuser -pairpass airticket < app/reservation/sample_data.sql
   ```

   On Windows, run these two in Command Prompt (not PowerShell) and write the paths with
   backslashes: `app\reservation\schema.sql` and `app\reservation\sample_data.sql`.

6. Open <http://127.0.0.1:5001>.

To start again with fresh sample data, run `docker compose down -v`, then steps 4 and 5.

## Project structure

```
app/
├── Dockerfile
├── requirements.txt
└── reservation/          Flask application package
    ├── routes/           One blueprint per feature area (auth, public, bookings, staff, reports, ...)
    ├── templates/        Jinja2 templates, grouped by blueprint
    ├── static/           CSS and JavaScript
    ├── sql.py            Query helpers; all SQL uses %s parameters
    ├── database.py       MySQL connection per request
    ├── flights.py        Flight search, status and pricing shared by several pages
    ├── validation.py     Form input parsing
    ├── dates.py          Date helpers for reports
    ├── schema.sql        Table definitions
    └── sample_data.sql   Sample data
```

## Database

Tables are defined in [`app/reservation/schema.sql`](app/reservation/schema.sql).

| Table | Description |
|---|---|
| `Airline` | Airlines |
| `Airport` | Airports (city, country, domestic / international / both) |
| `Airplane` | Airplanes owned by an airline |
| `Flight` | Flights, keyed by airline, flight number and departure time |
| `Ticket` | Tickets for a flight |
| `Customer` | Customer accounts |
| `Staff` / `Staff_Phone` | Airline staff accounts and their phone numbers |
| `Review` | A customer's rating and comment for a flight |