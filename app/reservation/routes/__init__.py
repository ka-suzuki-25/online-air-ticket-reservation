from . import auth, customer, public, staff, airport, reviews, spending

BLUEPRINTS = (
    auth.bp,
    public.bp,
    customer.bp,
    staff.bp,
    reviews.bp,
    spending.bp,
    airport.bp,
)

def register_blueprints(app):
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)