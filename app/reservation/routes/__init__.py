from . import (auth, bookings, customer, public, staff, flight_management,
               reports, airplane, airport, reviews, spending)

BLUEPRINTS = (
    auth.bp,
    public.bp,
    customer.bp,
    bookings.bp,
    staff.bp,
    flight_management.bp,
    reports.bp,
    reviews.bp,
    spending.bp,
    airplane.bp,
    airport.bp,
)

def register_blueprints(app):
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)
