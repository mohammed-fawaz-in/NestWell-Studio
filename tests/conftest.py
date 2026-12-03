import io
from datetime import timedelta

import pytest
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import Category, PricingRule, Service, User
from app.services import booking_service as bs
from app.services.auth_service import ensure_roles, get_role
from app.utils.security import reset_rate_limits

PASSWORD = "Sup3rsecret"


@pytest.fixture
def app(tmp_path):
    app = create_app("testing")
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    reset_rate_limits()
    with app.app_context():
        db.create_all()
        ensure_roles()
        db.session.add(Service(name="Modular kitchens", slug="modular-kitchens", short_description="Kitchens", is_active=True))
        db.session.add(Service(name="Hidden service", slug="hidden", is_active=False))
        db.session.add(Category(name="Residential", slug="residential"))
        for i, (g, k, label, v) in enumerate([
            ("rate", "apartment", "Apartment", 1800), ("quality", "standard", "Standard", 1),
            ("design", "modern", "Modern", 1), ("kitchen", "none", "None", 0), ("kitchen", "basic", "Basic", 250000),
            ("extra", "bedroom", "Bedroom", 90000),
        ]):
            db.session.add(PricingRule(group=g, key=k, label=label, value=v, sort_order=i))
        db.session.commit()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(email, role="customer", name="Test User", password=PASSWORD, active=True):
    user = User(full_name=name, email=email, email_verified=True, is_active_account=active)
    user.set_password(password)
    user.roles.append(get_role(role))
    db.session.add(user)
    db.session.commit()
    return user


def login(client, email, password=PASSWORD, admin=False):
    url = "/api/admin/login" if admin else "/api/auth/login"
    return client.post(url, json={"email": email, "password": password})


@pytest.fixture
def customer(app):
    return make_user("alice@example.com", "customer", "Alice Customer")


@pytest.fixture
def other_customer(app):
    return make_user("bob@example.com", "customer", "Bob Other")


@pytest.fixture
def staff(app):
    return make_user("staff@example.com", "staff", "Sam Staff")


@pytest.fixture
def admin(app):
    return make_user("admin@example.com", "admin", "Ada Admin")


@pytest.fixture
def superadmin(app):
    return make_user("root@example.com", "super_admin", "Root Owner")


def customer_client(app, email):
    c = app.test_client()
    assert login(c, email).status_code == 200
    return c


def admin_client(app, email):
    c = app.test_client()
    assert login(c, email, admin=True).status_code == 200
    return c


def open_day(offset=0):
    """An open (non-Sunday) date inside the booking window. offset picks later ones."""
    day = bs.booking_window()[0]
    found = -1
    while True:
        if bs.day_is_open(day):
            found += 1
            if found == offset:
                return day
        day += timedelta(days=1)


def booking_payload(day=None, time="10:00", email="guest@example.com", **over):
    service = Service.query.filter_by(slug="modular-kitchens").first()
    body = {
        "name": "Guest Person", "email": email, "phone": "+91 98765 43210", "service_id": service.id,
        "property_type": "apartment", "property_location": "Mangaluru", "property_size_sqft": 1200,
        "date": (day or open_day()).isoformat(), "time": time,
    }
    body.update(over)
    return body


def png_bytes(size=(40, 30), color=(120, 100, 80)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    buf.seek(0)
    return buf
