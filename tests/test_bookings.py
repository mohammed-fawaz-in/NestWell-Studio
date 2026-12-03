import csv
import io
from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Appointment, Booking
from app.services import booking_service as bs

from .conftest import admin_client, booking_payload, customer_client, open_day


def book(client, **kw):
    return client.post("/api/bookings", json=booking_payload(**kw))


def test_guest_can_book(client):
    res = book(client)
    assert res.status_code == 201
    data = res.get_json()["data"]
    assert data["reference"].startswith("BK-") and data["is_guest"] is True
    b = Booking.query.filter_by(reference=data["reference"]).first()
    assert b.status == "pending" and b.user_id is None and b.appointment.is_active
    assert [h.to_status for h in b.history] == ["pending"]


def test_logged_in_booking_is_linked_to_customer(app, customer):
    c = customer_client(app, "alice@example.com")
    ref = book(c, email="alice@example.com").get_json()["data"]["reference"]
    assert Booking.query.filter_by(reference=ref).first().user_id == customer.id
    assert len(c.get("/api/customer/bookings").get_json()["data"]) == 1


def test_double_booking_is_refused(client):
    assert book(client).status_code == 201
    second = book(client, email="someone.else@example.com")
    assert second.status_code == 409
    assert Appointment.query.count() == 1


def test_database_itself_blocks_double_booking(app, client):
    book(client)
    day = open_day()
    from datetime import time
    clash = Booking.query.first()
    dup = Booking(reference="BK-DUPLICAT", contact_name="x", contact_email="x@example.com", contact_phone="1234567",
                  service_id=clash.service_id, property_type="villa", property_location="y")
    dup.appointment = Appointment(slot_date=day, slot_time=time(10, 0))
    db.session.add(dup)
    with pytest.raises(IntegrityError):
        db.session.flush()
    db.session.rollback()


def test_other_slots_same_day_still_free(client):
    book(client)
    slots = client.get(f"/api/bookings/slots?date={open_day().isoformat()}").get_json()["data"]["slots"]
    state = {s["time"]: s["available"] for s in slots}
    assert state["10:00"] is False and state["11:30"] is True


def test_invalid_booking_inputs(client):
    assert book(client, date=(open_day() - timedelta(days=60)).isoformat()).status_code == 400   # past
    sunday = open_day()
    while sunday.weekday() != 6:
        sunday += timedelta(days=1)
    assert book(client, day=sunday).status_code == 400                                         # closed day
    assert book(client, time="03:33").status_code == 400                                       # not a slot
    assert book(client, email="bad").status_code == 422
    assert book(client, service_id=9999).status_code == 400
    assert book(client, phone="").status_code == 422
    assert book(client, property_type="castle").status_code == 422
    inactive = book(client, service_id=2)
    assert inactive.status_code == 400                                                         # inactive service


def test_pending_requests_per_email_are_capped(client):
    codes = [book(client, day=open_day(i), time="10:00").status_code for i in range(7)]
    assert codes[:5] == [201] * 5 and set(codes[5:]) == {429}


def test_admin_confirms_and_history_is_recorded(app, client, staff):
    ref = book(client).get_json()["data"]["reference"]
    c = admin_client(app, "staff@example.com")
    bid = c.get("/api/admin/bookings").get_json()["data"]["items"][0]["id"]
    res = c.put(f"/api/admin/bookings/{bid}", json={"status": "confirmed", "note": "See you then"})
    assert res.status_code == 200 and res.get_json()["data"]["status"] == "confirmed"
    hist = c.get(f"/api/admin/bookings/{bid}").get_json()["data"]["history"]
    assert [h["to_status"] for h in hist] == ["pending", "confirmed"] and hist[-1]["changed_by"] == "Sam Staff"
    assert Booking.query.filter_by(reference=ref).first().status == "confirmed"


def test_illegal_status_jump_refused(app, client, staff):
    book(client)
    c = admin_client(app, "staff@example.com")
    bid = c.get("/api/admin/bookings").get_json()["data"]["items"][0]["id"]
    assert c.put(f"/api/admin/bookings/{bid}", json={"status": "completed"}).status_code == 400
    assert c.put(f"/api/admin/bookings/{bid}", json={"status": "nonsense"}).status_code == 422


def test_cancelling_frees_the_slot(app, client, staff):
    book(client)
    c = admin_client(app, "staff@example.com")
    bid = c.get("/api/admin/bookings").get_json()["data"]["items"][0]["id"]
    c.put(f"/api/admin/bookings/{bid}", json={"status": "cancelled"})
    assert book(client, email="next@example.com").status_code == 201
    # and the cancelled one can't be reopened onto a slot that's now taken
    assert c.put(f"/api/admin/bookings/{bid}", json={"status": "pending"}).status_code == 409


def test_admin_reschedule_and_assign(app, client, staff, admin):
    book(client)
    c = admin_client(app, "staff@example.com")
    bid = c.get("/api/admin/bookings").get_json()["data"]["items"][0]["id"]
    new_day = open_day(1).isoformat()
    res = c.put(f"/api/admin/bookings/{bid}", json={"appointment_date": new_day, "appointment_time": "14:00",
                                                    "assigned_staff_id": staff.id, "internal_notes": "Call first"})
    data = res.get_json()["data"]
    assert res.status_code == 200 and data["appointment_date"] == new_day and data["appointment_time"] == "14:00"
    assert data["assigned_staff"] == "Sam Staff" and data["internal_notes"] == "Call first"
    assert c.put(f"/api/admin/bookings/{bid}", json={"assigned_staff_id": 99999}).status_code == 422


def test_customers_only_see_their_own_bookings(app, customer, other_customer):
    alice = customer_client(app, "alice@example.com")
    book(alice, email="alice@example.com")
    bid = alice.get("/api/customer/bookings").get_json()["data"][0]["id"]
    bob = customer_client(app, "bob@example.com")
    assert bob.get("/api/customer/bookings").get_json()["data"] == []
    assert bob.get(f"/api/customer/bookings/{bid}").status_code == 404
    assert bob.post(f"/api/customer/bookings/{bid}/request-change", json={"kind": "cancel"}).status_code == 404


def test_customer_cancel_request_reaches_admin(app, customer, staff):
    alice = customer_client(app, "alice@example.com")
    book(alice, email="alice@example.com")
    bid = alice.get("/api/customer/bookings").get_json()["data"][0]["id"]
    assert alice.post(f"/api/customer/bookings/{bid}/request-change", json={"kind": "cancel", "message": "Sorry"}).status_code == 200
    assert alice.post(f"/api/customer/bookings/{bid}/request-change", json={"kind": "cancel"}).status_code == 409   # duplicate
    s = admin_client(app, "staff@example.com")
    detail = s.get(f"/api/admin/bookings/{bid}").get_json()["data"]
    assert detail["requests"][0]["kind"] == "cancel" and detail["requests"][0]["status"] == "open"
    s.put(f"/api/admin/bookings/{bid}", json={"status": "cancelled"})
    assert s.get(f"/api/admin/bookings/{bid}").get_json()["data"]["requests"][0]["status"] == "resolved"


def test_guest_lookup_needs_reference_and_matching_email(client):
    ref = book(client).get_json()["data"]["reference"]
    ok = client.post("/api/bookings/lookup", json={"reference": ref.lower(), "email": "guest@example.com"})
    assert ok.status_code == 200 and ok.get_json()["data"]["reference"] == ref
    assert client.post("/api/bookings/lookup", json={"reference": ref, "email": "other@example.com"}).status_code == 404
    assert client.post("/api/bookings/lookup", json={"reference": "BK-NOPE1234", "email": "guest@example.com"}).status_code == 404


def test_csv_export_and_formula_injection(app, client, staff):
    book(client, name="=HYPERLINK(\"http://evil\")")
    c = admin_client(app, "staff@example.com")
    res = c.get("/api/admin/bookings/export.csv")
    assert res.status_code == 200 and res.mimetype == "text/csv"
    rows = list(csv.reader(io.StringIO(res.get_data(as_text=True))))
    assert rows[0][0] == "Reference" and len(rows) == 2
    assert rows[1][2].startswith("'=")       # neutralised so Excel won't run it


def test_admin_booking_search_and_filters(app, client, staff):
    book(client)
    book(client, day=open_day(1), email="second@example.com", name="Second Person")
    c = admin_client(app, "staff@example.com")
    q = lambda s: c.get(f"/api/admin/bookings?{s}").get_json()["data"]["total"]
    assert q("") == 2 and q("q=second@") == 1 and q("status=confirmed") == 0 and q("status=pending") == 2
    assert q(f"date_from={open_day(1).isoformat()}") == 1
