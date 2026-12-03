import pytest
from sqlalchemy import func

from app.extensions import db
from app.models import Booking, Conversation, Notification, Project, Service, User, get_setting

from .conftest import admin_client, booking_payload, customer_client

PUBLIC_PAGES = ["/", "/about", "/portfolio", "/services", "/contact", "/estimator", "/inspiration", "/faq", "/track",
                "/book", "/login", "/register", "/forgot-password", "/admin/login"]


@pytest.mark.parametrize("url", PUBLIC_PAGES)
def test_public_pages_render(client, url):
    res = client.get(url)
    assert res.status_code == 200 and b"<html" in res.data


def test_service_pages(client):
    assert client.get("/services/modular-kitchens").status_code == 200
    assert client.get("/services/hidden").status_code == 404          # inactive services aren't public
    assert client.get("/api/services").get_json()["data"][0]["slug"] == "modular-kitchens"


def test_customer_and_admin_pages_render_for_the_right_people(app, customer, admin, superadmin):
    c = customer_client(app, "alice@example.com")
    for url in ("/account", "/account/bookings", "/account/messages", "/account/saved", "/account/profile", "/account/notifications"):
        assert c.get(url).status_code == 200, url
    a = admin_client(app, "root@example.com")
    for url in ("/admin", "/admin/bookings", "/admin/messages", "/admin/customers", "/admin/portfolio", "/admin/categories",
                "/admin/services", "/admin/testimonials", "/admin/faqs", "/admin/team", "/admin/inspiration",
                "/admin/pricing", "/admin/settings", "/admin/logs", "/admin/staff"):
        assert a.get(url).status_code == 200, url


def test_error_handling_json_and_html(client):
    res = client.get("/api/nothing-here")
    assert res.status_code == 404 and res.get_json()["ok"] is False
    page = client.get("/nothing-here")
    assert page.status_code == 404 and b"404" in page.data
    assert client.post("/api/enquiries", data="not json at all", content_type="application/json").status_code == 422


def test_estimator(client):
    opts = client.get("/api/estimator/options").get_json()["data"]
    assert {o["key"] for o in opts["rate"]} == {"apartment"} and "value" not in opts["rate"][0]   # prices stay server side
    body = {"property_type": "apartment", "size_sqft": 1000, "bedrooms": 2, "kitchen": "basic", "quality": "standard", "design": "modern"}
    res = client.post("/api/estimate", json=body).get_json()["data"]
    # 1000 sqft * 1800 + 2 bedrooms * 90000 + 250000 kitchen = 2,230,000
    assert res["low"] < 2_230_000 < res["high"] and "not a quotation" in res["disclaimer"]
    assert client.post("/api/estimate", json={**body, "size_sqft": 5}).status_code == 422
    assert client.post("/api/estimate", json={**body, "property_type": "castle"}).status_code == 422


def test_dashboard_numbers_come_from_the_database(app, client, staff):
    c = admin_client(app, "staff@example.com")
    s = c.get("/api/admin/dashboard").get_json()["data"]["stats"]
    assert s["bookings"] == 0 and s["enquiries"] == 0 and s["customers"] == 0
    client.post("/api/bookings", json=booking_payload())
    client.post("/api/enquiries", json={"email": "v@example.com", "message": "Hello there, long enough"})
    s = c.get("/api/admin/dashboard").get_json()["data"]
    assert s["stats"]["bookings"] == 1 and s["stats"]["pending_bookings"] == 1
    assert s["stats"]["enquiries"] == 1 and s["stats"]["unread_messages"] == 1
    assert sum(s["charts"]["bookings"]) == 1 and len(s["charts"]["labels"]) == 6
    assert s["upcoming"][0]["contact_email"] == "guest@example.com"


def test_staff_get_notified_of_new_bookings_and_enquiries(app, client, staff):
    client.post("/api/bookings", json=booking_payload())
    client.post("/api/enquiries", json={"email": "v@example.com", "message": "Hello there, long enough"})
    kinds = {n.kind for n in Notification.query.filter_by(user_id=staff.id)}
    assert kinds == {"booking_new", "enquiry_new"}


def test_customer_data_is_never_exposed(app, customer, admin):
    c = customer_client(app, "alice@example.com")
    body = c.get("/api/customer/profile").get_data(as_text=True)
    assert "password" not in body and "hash" not in body
    a = admin_client(app, "admin@example.com")
    listing = a.get("/api/admin/customers").get_data(as_text=True)
    detail = a.get(f"/api/admin/customers/{customer.id}").get_data(as_text=True)
    assert "password" not in listing + detail and "token" not in listing + detail


def test_admin_suspends_customer(app, customer, admin):
    c = customer_client(app, "alice@example.com")
    a = admin_client(app, "admin@example.com")
    assert a.put(f"/api/admin/customers/{customer.id}", json={"is_active": False}).status_code == 200
    assert c.get("/api/customer/profile").status_code == 401           # existing session dies
    assert app.test_client().post("/api/auth/login", json={"email": "alice@example.com", "password": "Sup3rsecret"}).status_code == 401


def test_saved_projects(app, customer, admin):
    from .test_portfolio import create_project
    a = admin_client(app, "admin@example.com")
    pid = create_project(a).get_json()["data"]["id"]
    c = customer_client(app, "alice@example.com")
    assert c.post("/api/customer/saved-projects", json={"project_id": pid}).status_code == 201
    assert c.post("/api/customer/saved-projects", json={"project_id": pid}).status_code == 201       # idempotent
    assert len(c.get("/api/customer/saved-projects").get_json()["data"]) == 1
    assert c.post("/api/customer/saved-projects", json={"project_id": 999}).status_code == 404
    assert c.delete(f"/api/customer/saved-projects/{pid}").status_code == 200
    assert c.get("/api/customer/saved-projects").get_json()["data"] == []


def test_settings_validation_and_effect(app, admin, client):
    a = admin_client(app, "admin@example.com")
    assert a.put("/api/admin/settings", json={"map_embed_url": "https://evil.example/x"}).status_code == 422
    assert a.put("/api/admin/settings", json={"instagram_url": "javascript:alert(1)"}).status_code == 422
    assert a.put("/api/admin/settings", json={"contact_email": "nope"}).status_code == 422
    assert a.put("/api/admin/settings", json={"booking_slot_times": "25:99"}).status_code == 422
    ok = a.put("/api/admin/settings", json={"studio_name": "Atelier Nord", "contact_phone": "+91 99999 11111"})
    assert ok.status_code == 200
    page = client.get("/contact").get_data(as_text=True)
    assert "Atelier Nord" in page and "+91 99999 11111" in page


def test_activity_log_records_actions(app, admin, staff, client):
    a = admin_client(app, "admin@example.com")
    client.post("/api/bookings", json=booking_payload())
    s = admin_client(app, "staff@example.com")
    bid = s.get("/api/admin/bookings").get_json()["data"]["items"][0]["id"]
    s.put(f"/api/admin/bookings/{bid}", json={"status": "confirmed"})
    actions = {l["action"] for l in a.get("/api/admin/activity-logs").get_json()["data"]["items"]}
    assert {"login", "booking_update"} <= actions
    client.post("/api/admin/login", json={"email": "admin@example.com", "password": "wrong"})
    assert "login_failed" in {l["action"] for l in a.get("/api/admin/activity-logs").get_json()["data"]["items"]}


def test_relationships_load_together(app, customer, client):
    c = customer_client(app, "alice@example.com")
    c.post("/api/bookings", json=booking_payload(email="alice@example.com"))
    b = Booking.query.first()
    assert b.user.email == "alice@example.com" and b.service.name == "Modular kitchens"
    assert b.appointment.booking is b and customer.bookings.count() == 1


def test_robots_and_sitemap(client):
    robots = client.get("/robots.txt")
    assert robots.status_code == 200 and b"Disallow: /admin" in robots.data and b"sitemap.xml" in robots.data
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200 and b"<urlset" in sitemap.data


def test_whatsapp_button_follows_the_setting(app, client, superadmin):
    assert b"wa.me" not in client.get("/").data              # hidden until a number is saved
    a = admin_client(app, "root@example.com")
    bad = a.put("/api/admin/settings", json={"whatsapp_number": "12"})
    assert bad.status_code == 422
    good = a.put("/api/admin/settings", json={"whatsapp_number": "+91 98765-43210"})
    assert good.status_code == 200
    assert b"https://wa.me/919876543210" in client.get("/").data


def test_clear_samples_removes_only_the_fake_rows(app):
    from app.extensions import db
    from app.models import Testimonial
    from app.seed import clear_samples

    with app.app_context():
        db.session.add(Testimonial(author_name="Sample client A", content="x" * 20, rating=5))
        db.session.add(Testimonial(author_name="A Real Person", content="x" * 20, rating=5))
        db.session.commit()
        assert clear_samples() == 1
        assert [t.author_name for t in Testimonial.query.all()] == ["A Real Person"]
