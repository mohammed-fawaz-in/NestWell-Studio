from flask import Blueprint, render_template, request
from flask_login import current_user

from ..extensions import db
from ..models import PROPERTY_LABELS, PROPERTY_TYPES, Booking, Service
from ..services import booking_service as bs
from ..utils.http import fail, ok, payload
from ..utils.security import rate_limit
from ..utils.validation import Fields, parse_date

bp = Blueprint("bookings", __name__)


@bp.get("/book")
def book_page():
    services = Service.query.filter_by(is_active=True, deleted_at=None).order_by(Service.sort_order, Service.id).all()
    preselect = request.args.get("service", "")
    first, last = bs.booking_window()
    prefill = {}
    if current_user.is_authenticated and current_user.is_customer:
        prefill = {"name": current_user.full_name, "email": current_user.email, "phone": current_user.phone or ""}
    return render_template(
        "public/book.html", services=services, preselect=preselect, prefill=prefill,
        property_types=[(k, PROPERTY_LABELS[k]) for k in PROPERTY_TYPES],
        window_first=first.isoformat(), window_last=last.isoformat(),
    )


@bp.get("/api/bookings/availability")
def api_month():
    today = bs.studio_today()
    year = request.args.get("year", today.year, type=int)
    month = request.args.get("month", today.month, type=int)
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        return fail("Invalid month.", 422)
    first, last = bs.booking_window()
    return ok({"days": bs.month_availability(year, month), "first": first.isoformat(), "last": last.isoformat()})


@bp.get("/api/bookings/slots")
def api_slots():
    day = parse_date(request.args.get("date", ""))
    if not day:
        return fail("Choose a valid date.", 422)
    return ok({"date": day.isoformat(), "slots": bs.slots_for(day)})


@bp.post("/api/bookings")
@rate_limit("10/hour", "booking")
def api_create_booking():
    data = payload()
    if data.get("website"):  # honeypot
        return ok({"reference": "BK-XXXXXXXX"}, "Booking request received.", 201)

    f = Fields(data)
    f.text("name", "Name", required=True, max_len=120, min_len=2)
    f.email()
    f.phone(required=True)
    f.integer("service_id", "Service", required=True, minimum=1)
    f.choice("property_type", PROPERTY_TYPES, "Property type")
    f.text("property_location", "Property location", required=True, max_len=200)
    f.integer("property_size_sqft", "Property size", minimum=50, maximum=1_000_000)
    f.integer("estimated_budget", "Estimated budget", minimum=0, maximum=1_000_000_000)
    f.text("description", "Project description", max_len=3000)
    f.date("date", "Appointment date")
    f.time("time", "Appointment time")
    if not f.ok:
        return fail("Please fix the highlighted fields.", 422, f.errors)

    user = current_user._get_current_object() if current_user.is_authenticated and current_user.is_customer else None
    try:
        booking = bs.create_booking(f.clean, user)
        db.session.commit()
    except bs.BookingError as err:
        db.session.rollback()
        return fail(err.message, err.status, {err.field: err.message} if err.field else None)

    bs.announce_new_booking(booking)
    db.session.commit()
    return ok(
        {"reference": booking.reference, "booking": booking.to_dict(), "is_guest": user is None},
        "Booking request received.", 201,
    )


# ---- guest lookup (reference + email) ----------------------------------

def _find(reference, email):
    f = Fields({"reference": reference, "email": email})
    ref = f.text("reference", required=True, max_len=20)
    mail = f.email()
    if not f.ok:
        return None
    return Booking.query.filter(Booking.reference == ref.upper(), Booking.contact_email == mail).first()


@bp.post("/api/bookings/lookup")
@rate_limit("10/hour", "booking_lookup")
def api_lookup():
    data = payload()
    booking = _find(data.get("reference"), data.get("email"))
    if not booking:
        # one message for "wrong ref" and "wrong email" so references can't be guessed
        return fail("We couldn't find a booking with that reference and email.", 404)
    out = booking.to_dict()
    out["history"] = [h.to_dict() for h in booking.history]
    out["open_requests"] = [r.to_dict() for r in booking.change_requests if r.status == "open"]
    return ok(out)


@bp.post("/api/bookings/request-change")
@rate_limit("10/hour", "booking_change")
def api_guest_change():
    data = payload()
    booking = _find(data.get("reference"), data.get("email"))
    if not booking:
        return fail("We couldn't find a booking with that reference and email.", 404)
    f = Fields(data)
    kind = f.choice("kind", ("cancel", "reschedule"), "Request type")
    f.text("message", "Message", max_len=1000)
    pref_date = f.date("preferred_date", "Preferred date", required=False)
    pref_time = f.time("preferred_time", "Preferred time", required=False)
    if not f.ok:
        return fail("Please check the form.", 422, f.errors)
    try:
        bs.request_change(booking, None, kind, pref_date, pref_time, f.clean["message"])
        db.session.commit()
    except bs.BookingError as err:
        db.session.rollback()
        return fail(err.message, err.status, {err.field: err.message} if err.field else None)
    return ok(message="Request sent. The studio will confirm by email.")
