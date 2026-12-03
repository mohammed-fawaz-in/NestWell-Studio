from collections import Counter
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import (
    Appointment, Booking, BookingChangeRequest, BookingStatusHistory, Service, get_setting,
)
from ..models.base import utcnow
from ..utils.text import new_reference
from ..utils.validation import parse_time
from . import email_service
from .notification_service import notify_staff, notify_user

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

# what an admin may move a booking to from each state
TRANSITIONS = {
    "pending": {"confirmed", "rejected", "cancelled"},
    "confirmed": {"in_progress", "completed", "cancelled", "pending"},
    "in_progress": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": {"pending"},
    "rejected": {"pending"},
}
FREES_SLOT = {"cancelled", "rejected"}
MAX_OPEN_REQUESTS_PER_EMAIL = 5


class BookingError(Exception):
    def __init__(self, message, field=None, status=400):
        super().__init__(message)
        self.message = message
        self.field = field
        self.status = status


# ---- calendar rules ---------------------------------------------------

def studio_today():
    tz = get_setting("studio_timezone", "UTC")
    try:
        return datetime.now(ZoneInfo(tz)).date()
    except Exception:
        return utcnow().date()


def slot_times():
    times = {parse_time(p.strip()) for p in (get_setting("booking_slot_times", "") or "").split(",")}
    return sorted(t for t in times if t)


def _closed_weekdays():
    out = set()
    for part in (get_setting("booking_closed_weekdays", "") or "").split(","):
        part = part.strip()
        if part.isdigit() and 0 <= int(part) <= 6:
            out.add(int(part))
    return out


def booking_window():
    lead = int(get_setting("booking_min_notice_days", "1") or 1)
    ahead = int(get_setting("booking_days_ahead", "60") or 60)
    today = studio_today()
    return today + timedelta(days=lead), today + timedelta(days=ahead)


def day_is_open(day):
    first, last = booking_window()
    return first <= day <= last and day.weekday() not in _closed_weekdays()


def slots_for(day):
    if not day_is_open(day):
        return []
    taken = {a.slot_time for a in Appointment.query.filter_by(slot_date=day, is_active=True)}
    return [{"time": t.strftime("%H:%M"), "available": t not in taken} for t in slot_times()]


def month_availability(year, month):
    """{ 'YYYY-MM-DD': free_slot_count } for open days of that month."""
    first, last = booking_window()
    start = date(year, month, 1)
    end = date(year + (month == 12), (month % 12) + 1, 1) - timedelta(days=1)
    start, end = max(start, first), min(end, last)
    if start > end:
        return {}
    rows = Appointment.query.filter(
        Appointment.is_active.is_(True), Appointment.slot_date >= start, Appointment.slot_date <= end
    ).all()
    used = Counter(r.slot_date for r in rows)
    total = len(slot_times())
    out, day = {}, start
    while day <= end:
        if day.weekday() not in _closed_weekdays():
            out[day.isoformat()] = max(total - used.get(day, 0), 0)
        day += timedelta(days=1)
    return out


# ---- creating and changing bookings -----------------------------------

def create_booking(data, user=None):
    day, slot = data["date"], data["time"]
    if not day_is_open(day):
        raise BookingError("That date isn't available. Please pick another.", "date")
    if slot not in slot_times():
        raise BookingError("That isn't one of our appointment times.", "time")

    service = Service.query.filter_by(id=data["service_id"], is_active=True, deleted_at=None).first()
    if not service:
        raise BookingError("Please choose a valid service.", "service_id")

    if Appointment.query.filter_by(slot_date=day, slot_time=slot, is_active=True).first():
        raise BookingError("Sorry, that slot has just been taken. Please choose another.", "time", 409)

    open_count = Booking.query.filter(
        Booking.contact_email == data["email"], Booking.status == "pending"
    ).count()
    if open_count >= MAX_OPEN_REQUESTS_PER_EMAIL:
        raise BookingError("You already have several pending requests. We'll be in touch about those first.", status=429)

    booking = Booking(
        reference=new_reference("BK", Booking),
        user_id=user.id if user else None,
        contact_name=data["name"],
        contact_email=data["email"],
        contact_phone=data["phone"],
        service_id=service.id,
        property_type=data["property_type"],
        property_location=data["property_location"],
        property_size_sqft=data.get("property_size_sqft"),
        estimated_budget=data.get("estimated_budget"),
        description=data.get("description"),
    )
    booking.appointment = Appointment(slot_date=day, slot_time=slot)
    booking.history.append(
        BookingStatusHistory(from_status=None, to_status="pending", changed_by_id=user.id if user else None,
                             note="Request submitted")
    )
    db.session.add(booking)
    try:
        # two people can pass the check above at the same moment. the partial unique index on
        # appointments is what really stops the double booking, we just translate the error
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise BookingError("Sorry, that slot has just been taken. Please choose another.", "time", 409)
    return booking


def announce_new_booking(booking):
    link = f"/admin/bookings?open={booking.id}"
    notify_staff(
        "booking_new", f"New booking {booking.reference}",
        f"{booking.contact_name} · {booking.service.name} · {booking.appointment.slot_date} "
        f"{booking.appointment.slot_time.strftime('%H:%M')}", link,
    )
    if booking.user_id:
        notify_user(booking.user_id, "booking_received", f"Booking {booking.reference} received",
                    "We'll confirm your slot shortly.", "/account/bookings")
    return email_service.send_booking_received(booking)


def change_status(booking, new_status, actor, note=None):
    old = booking.status
    if new_status == old:
        return booking
    if new_status not in TRANSITIONS.get(old, set()):
        raise BookingError(f"A {old.replace('_', ' ')} booking can't be moved to {new_status.replace('_', ' ')}.", "status")

    appt = booking.appointment
    if appt and old in FREES_SLOT and new_status not in FREES_SLOT:
        clash = Appointment.query.filter(
            Appointment.slot_date == appt.slot_date, Appointment.slot_time == appt.slot_time,
            Appointment.is_active.is_(True), Appointment.id != appt.id,
        ).first()
        if clash:
            raise BookingError("That slot has been given to someone else. Reschedule it first.", "status", 409)
        appt.is_active = True
    elif appt and new_status in FREES_SLOT:
        appt.is_active = False

    booking.status = new_status
    booking.history.append(
        BookingStatusHistory(from_status=old, to_status=new_status, changed_by_id=actor.id if actor else None, note=note)
    )
    if new_status == "cancelled":
        _close_requests(booking, "cancel")
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise BookingError("That slot is no longer free.", "status", 409)

    _tell_customer(booking, f"Your booking is now {booking.status_label.lower()}.")
    return booking


def reschedule(booking, day, slot, actor, note=None):
    if booking.status not in ("pending", "confirmed"):
        raise BookingError("Only pending or confirmed bookings can be rescheduled.", "status")
    if not day_is_open(day):
        raise BookingError("That date isn't available.", "date")
    if slot not in slot_times():
        raise BookingError("That isn't one of our appointment times.", "time")

    appt = booking.appointment
    clash = Appointment.query.filter(
        Appointment.slot_date == day, Appointment.slot_time == slot,
        Appointment.is_active.is_(True), Appointment.id != (appt.id if appt else 0),
    ).first()
    if clash:
        raise BookingError("That slot is already booked.", "time", 409)

    if appt is None:
        appt = Appointment(slot_date=day, slot_time=slot)
        booking.appointment = appt
    else:
        appt.slot_date, appt.slot_time, appt.is_active = day, slot, True

    booking.history.append(
        BookingStatusHistory(
            from_status=booking.status, to_status=booking.status, changed_by_id=actor.id if actor else None,
            note=note or f"Rescheduled to {day.isoformat()} {slot.strftime('%H:%M')}",
        )
    )
    _close_requests(booking, "reschedule")
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise BookingError("That slot was just taken.", "time", 409)

    _tell_customer(booking, f"Your appointment has been moved to {day.strftime('%A, %d %B')} at {slot.strftime('%H:%M')}.")
    return booking


def request_change(booking, user, kind, preferred_date=None, preferred_time=None, message=None):
    if booking.status in ("cancelled", "rejected", "completed"):
        raise BookingError("This booking is closed, so it can't be changed.")
    already = [r for r in booking.change_requests if r.status == "open" and r.kind == kind]
    if already:
        raise BookingError("You've already sent this request. We'll get back to you soon.", status=409)
    if kind == "reschedule":
        if not preferred_date or not preferred_time:
            raise BookingError("Please choose the date and time you'd like instead.", "preferred_date")
        if not day_is_open(preferred_date):
            raise BookingError("That date isn't available.", "preferred_date")
    req = BookingChangeRequest(
        kind=kind, requested_by_id=user.id if user else None, preferred_date=preferred_date,
        preferred_time=preferred_time, message=message,
    )
    booking.change_requests.append(req)
    notify_staff(
        "booking_change", f"{'Cancellation' if kind == 'cancel' else 'Reschedule'} request · {booking.reference}",
        message or f"{booking.contact_name} asked to {kind} their appointment.", f"/admin/bookings?open={booking.id}",
    )
    return req


def _close_requests(booking, kind):
    for req in booking.change_requests:
        if req.kind == kind and req.status == "open":
            req.status = "resolved"
            req.resolved_at = utcnow()


def _tell_customer(booking, headline):
    if booking.user_id:
        notify_user(booking.user_id, "booking_update", f"Booking {booking.reference}: {booking.status_label}",
                    headline, "/account/bookings")
    email_service.send_booking_update(booking, headline)
