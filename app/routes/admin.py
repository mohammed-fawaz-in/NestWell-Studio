import calendar
import csv
import io
from datetime import datetime, timedelta

from flask import Blueprint, Response, redirect, render_template, request, url_for
from flask_login import current_user, logout_user
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import joinedload

from ..extensions import db
from ..models import (
    BOOKING_STATUSES, CONVERSATION_STATUSES, DEFAULT_SETTINGS, ROLE_ADMIN, ROLE_CUSTOMER,
    ROLE_SUPER_ADMIN, STAFF_ROLES, ActivityLog, Appointment, Booking, Conversation, Message, Notification,
    Role, Setting, User, get_settings, invalidate_settings_cache, user_roles,
)
from ..models.base import iso, utcnow
from ..services import booking_service as bs
from ..services import email_service
from ..services.auth_service import get_role, sign_in
from ..services.notification_service import log_activity, notify_user
from ..services.upload_service import UploadError, delete_image, save_image
from ..utils.http import fail, ok, page_args, paged, payload
from ..utils.security import (
    admin_api, admin_page, rate_limit, safe_next, staff_api, staff_page, super_api, super_page,
)
from ..utils.text import csv_safe
from ..utils.validation import Fields, parse_date, parse_time, password_problem, valid_email, valid_phone
from .public import like_pattern

bp = Blueprint("admin", __name__)


def _me():
    return current_user._get_current_object()


# ---- pages ------------------------------------------------------------

@bp.get("/admin/login")
def login():
    if current_user.is_authenticated and current_user.is_staff_member:
        return redirect(url_for("admin.dashboard"))
    return render_template("admin/login.html", next=safe_next(request.args.get("next"), ""))


def _page(template):
    def view():
        return render_template(template)
    return view


def _add_page(path, endpoint, template, guard):
    bp.add_url_rule(path, endpoint, guard(_page(template)), methods=["GET"])


_add_page("/admin", "dashboard", "admin/dashboard.html", staff_page)
_add_page("/admin/bookings", "bookings_page", "admin/bookings.html", staff_page)
_add_page("/admin/messages", "messages_page", "admin/messages.html", staff_page)
_add_page("/admin/customers", "customers_page", "admin/customers.html", admin_page)
_add_page("/admin/portfolio", "portfolio_page", "admin/portfolio.html", admin_page)
_add_page("/admin/categories", "categories_page", "admin/categories.html", admin_page)
_add_page("/admin/services", "services_page", "admin/services.html", admin_page)
_add_page("/admin/testimonials", "testimonials_page", "admin/testimonials.html", admin_page)
_add_page("/admin/faqs", "faqs_page", "admin/faqs.html", admin_page)
_add_page("/admin/team", "team_page", "admin/team.html", admin_page)
_add_page("/admin/inspiration", "inspiration_page", "admin/inspiration.html", admin_page)
_add_page("/admin/pricing", "pricing_page", "admin/pricing.html", admin_page)
_add_page("/admin/settings", "settings_page", "admin/settings.html", admin_page)
_add_page("/admin/logs", "logs_page", "admin/logs.html", admin_page)
_add_page("/admin/staff", "staff_page", "admin/staff.html", super_page)


# ---- auth ---------------------------------------------------------------

@bp.post("/api/admin/login")
@rate_limit("15/hour", "admin_login")
def api_login():
    data = payload()
    f = Fields(data)
    f.email()
    password = str(data.get("password") or "")
    if not f.ok or not password:
        return fail("Enter your email and password.", 422)
    user, error = sign_in(f.clean["email"], password, remember=False, staff=True)
    if error:
        return fail(error, 401)
    return ok({"redirect": safe_next(data.get("next"), url_for("admin.dashboard")), "user": user.to_dict()})


@bp.post("/api/admin/logout")
@staff_api
def api_logout():
    log_activity("logout", user=_me())
    db.session.commit()
    logout_user()
    return ok({"redirect": url_for("admin.login")}, "Signed out.")


@bp.get("/api/admin/me")
@staff_api
def api_me():
    return ok(current_user.to_dict())


# ---- dashboard ----------------------------------------------------------

def _last_months(n=6):
    y, m = utcnow().year, utcnow().month
    out = []
    for _ in range(n):
        out.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return list(reversed(out))


def _series(model, months):
    first = months[0]
    start = datetime(first[0], first[1], 1)
    counts = {key: 0 for key in months}
    # bucketing in python keeps this portable between sqlite and postgres
    for (created,) in db.session.query(model.created_at).filter(model.created_at >= start):
        key = (created.year, created.month)
        if key in counts:
            counts[key] += 1
    return [counts[k] for k in months]


@bp.get("/api/admin/dashboard")
@staff_api
def api_dashboard():
    today = bs.studio_today()
    customers = (
        User.query.join(user_roles).join(Role)
        .filter(Role.name == ROLE_CUSTOMER, User.deleted_at.is_(None)).count()
    )
    by_status = dict(db.session.query(Booking.status, func.count(Booking.id)).group_by(Booking.status).all())
    live = Conversation.deleted_at.is_(None)
    unread = (
        db.session.query(func.count(Message.id)).join(Conversation)
        .filter(live, Message.sender_type != "staff", Message.read_at.is_(None)).scalar()
    )
    months = _last_months(6)
    labels = [f"{calendar.month_abbr[m]} {str(y)[2:]}" for y, m in months]
    bookings_series, enquiries_series = _series(Booking, months), _series(Conversation, months)

    recent_bookings = Booking.query.options(joinedload(Booking.service)).order_by(Booking.created_at.desc()).limit(6).all()
    upcoming = (
        Booking.query.join(Appointment)
        .filter(Appointment.slot_date >= today, Appointment.is_active.is_(True),
                Booking.status.in_(("pending", "confirmed")))
        .order_by(Appointment.slot_date, Appointment.slot_time).limit(6).all()
    )
    latest = (
        Conversation.query.filter(live, Conversation.is_archived.is_(False))
        .order_by(Conversation.last_message_at.desc()).limit(6).all()
    )
    activity = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(8).all() if current_user.has_role(*(ROLE_ADMIN, ROLE_SUPER_ADMIN)) else []

    return ok({
        "stats": {
            "customers": customers,
            "bookings": sum(by_status.values()),
            "pending_bookings": by_status.get("pending", 0),
            "confirmed_bookings": by_status.get("confirmed", 0),
            "completed_projects": by_status.get("completed", 0),
            "enquiries": Conversation.query.filter(live).count(),
            "unread_messages": unread or 0,
            "bookings_this_month": bookings_series[-1],
            "enquiries_this_month": enquiries_series[-1],
        },
        "charts": {
            "labels": labels,
            "bookings": bookings_series,
            "enquiries": enquiries_series,
            "status": {s: by_status.get(s, 0) for s in BOOKING_STATUSES},
        },
        "recent_bookings": [b.to_dict(admin=True) for b in recent_bookings],
        "upcoming": [b.to_dict(admin=True) for b in upcoming],
        "latest_messages": _conversation_rows(latest),
        "recent_activity": [a.to_dict() for a in activity],
    })


# ---- bookings -----------------------------------------------------------

def _booking_query():
    query = Booking.query.join(Appointment).options(joinedload(Booking.service), joinedload(Booking.assigned_staff))
    status = request.args.get("status", "").strip()
    if status in BOOKING_STATUSES:
        query = query.filter(Booking.status == status)
    service_id = request.args.get("service_id", type=int)
    if service_id:
        query = query.filter(Booking.service_id == service_id)
    q = request.args.get("q", "").strip()[:80]
    if q:
        pat = like_pattern(q)
        query = query.filter(or_(
            Booking.reference.ilike(pat, escape="\\"), Booking.contact_name.ilike(pat, escape="\\"),
            Booking.contact_email.ilike(pat, escape="\\"), Booking.contact_phone.ilike(pat, escape="\\"),
            Booking.property_location.ilike(pat, escape="\\"),
        ))
    start, end = parse_date(request.args.get("date_from")), parse_date(request.args.get("date_to"))
    if start:
        query = query.filter(Appointment.slot_date >= start)
    if end:
        query = query.filter(Appointment.slot_date <= end)
    sort = request.args.get("sort", "created_desc")
    order = {
        "date_asc": (Appointment.slot_date.asc(), Appointment.slot_time.asc()),
        "date_desc": (Appointment.slot_date.desc(), Appointment.slot_time.desc()),
        "created_asc": (Booking.created_at.asc(),),
    }.get(sort, (Booking.created_at.desc(),))
    return query.order_by(*order)


@bp.get("/api/admin/bookings")
@staff_api
def api_bookings():
    return ok(paged(_booking_query(), lambda b: b.to_dict(admin=True)))


@bp.get("/api/admin/bookings/export.csv")
@staff_api
def api_bookings_csv():
    rows = _booking_query().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Reference", "Status", "Customer", "Email", "Phone", "Service", "Property type", "Location",
        "Size (sqft)", "Budget", "Appointment date", "Appointment time", "Assigned to", "Guest booking", "Created (UTC)",
    ])
    for b in rows:
        d = b.to_dict(admin=True)
        writer.writerow([csv_safe(v) for v in (
            d["reference"], d["status_label"], d["contact_name"], d["contact_email"], d["contact_phone"],
            d["service"]["name"] if d["service"] else "", d["property_type_label"], d["property_location"],
            d["property_size_sqft"], d["estimated_budget"], d["appointment_date"], d["appointment_time"],
            d["assigned_staff"], "yes" if d["is_guest"] else "no", d["created_at"],
        )])
    log_activity("booking_export", detail=f"{len(rows)} rows", user=_me())
    db.session.commit()
    return Response(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=bookings.csv"},
    )


@bp.get("/api/admin/bookings/<int:booking_id>")
@staff_api
def api_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking:
        return fail("Booking not found.", 404)
    data = booking.to_dict(admin=True)
    data["history"] = [h.to_dict() for h in booking.history]
    data["requests"] = [r.to_dict() for r in booking.change_requests]
    return ok(data)


@bp.put("/api/admin/bookings/<int:booking_id>")
@staff_api
def api_booking_update(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking:
        return fail("Booking not found.", 404)
    data = payload()
    me = _me()
    done = []
    try:
        if "internal_notes" in data:
            booking.internal_notes = (str(data["internal_notes"] or "").strip()[:5000]) or None
            done.append("notes")

        if "assigned_staff_id" in data:
            raw = data["assigned_staff_id"]
            if raw in (None, "", 0, "0"):
                booking.assigned_staff_id = None
            else:
                person = db.session.get(User, int(raw)) if str(raw).isdigit() else None
                if not person or not person.is_staff_member or not person.is_active:
                    return fail("Pick an active staff member.", 422, {"assigned_staff_id": "Invalid staff member."})
                booking.assigned_staff_id = person.id
            done.append("assignment")

        if data.get("appointment_date") and data.get("appointment_time"):
            day, slot = parse_date(data["appointment_date"]), parse_time(data["appointment_time"])
            if not day or not slot:
                return fail("Invalid date or time.", 422)
            cur = booking.appointment
            if not cur or cur.slot_date != day or cur.slot_time != slot:
                bs.reschedule(booking, day, slot, me, (data.get("note") or "").strip()[:500] or None)
                done.append("reschedule")

        new_status = (data.get("status") or "").strip()
        if new_status:
            if new_status not in BOOKING_STATUSES:
                return fail("Unknown status.", 422, {"status": "Unknown status."})
            if new_status != booking.status:
                bs.change_status(booking, new_status, me, (data.get("note") or "").strip()[:500] or None)
                done.append(f"status→{new_status}")

        if not done:
            return ok(booking.to_dict(admin=True), "Nothing to change.")
        log_activity("booking_update", "booking", booking.id, f"{booking.reference}: {', '.join(done)}", me)
        db.session.commit()
    except bs.BookingError as err:
        db.session.rollback()
        return fail(err.message, err.status, {err.field: err.message} if err.field else None)

    out = booking.to_dict(admin=True)
    out["history"] = [h.to_dict() for h in booking.history]
    out["requests"] = [r.to_dict() for r in booking.change_requests]
    return ok(out, "Booking updated.")


@bp.get("/api/admin/staff-options")
@staff_api
def api_staff_options():
    rows = (
        User.query.join(user_roles).join(Role)
        .filter(Role.name.in_(STAFF_ROLES), User.is_active_account.is_(True), User.deleted_at.is_(None))
        .distinct().order_by(User.full_name).all()
    )
    return ok([{"id": u.id, "full_name": u.full_name, "role": u.primary_role} for u in rows])


# ---- enquiries / conversations ---------------------------------------------

def _unread_filter():
    return Conversation.messages.any(and_(Message.sender_type != "staff", Message.read_at.is_(None)))


def _conversation_rows(convos):
    ids = [c.id for c in convos]
    unread, last = {}, {}
    if ids:
        unread = dict(
            db.session.query(Message.conversation_id, func.count(Message.id))
            .filter(Message.conversation_id.in_(ids), Message.sender_type != "staff", Message.read_at.is_(None))
            .group_by(Message.conversation_id).all()
        )
        newest = db.session.query(func.max(Message.id)).filter(Message.conversation_id.in_(ids)).group_by(Message.conversation_id)
        for m in Message.query.filter(Message.id.in_(newest)):
            last[m.conversation_id] = m
    return [
        {
            "id": c.id, "reference": c.reference, "source": c.source, "subject": c.subject,
            "contact_name": c.contact_name, "contact_email": c.contact_email, "status": c.status,
            "is_archived": c.is_archived, "unread": unread.get(c.id, 0),
            "created_at": iso(c.created_at), "last_message_at": iso(c.last_message_at),
            "preview": last[c.id].body[:140] if c.id in last else "",
        }
        for c in convos
    ]


@bp.get("/api/admin/enquiries")
@staff_api
def api_enquiries():
    query = Conversation.query.options(joinedload(Conversation.user)).filter(Conversation.deleted_at.is_(None))
    query = query.filter(Conversation.is_archived.is_(request.args.get("archived") in ("1", "true")))
    status = request.args.get("status", "")
    if status in CONVERSATION_STATUSES:
        query = query.filter(Conversation.status == status)
    source = request.args.get("source", "")
    if source in ("guest", "customer"):
        query = query.filter(Conversation.source == source)
    if request.args.get("unread") in ("1", "true"):
        query = query.filter(_unread_filter())
    q = request.args.get("q", "").strip()[:80]
    if q:
        pat = like_pattern(q)
        query = query.filter(or_(
            Conversation.guest_email.ilike(pat, escape="\\"), Conversation.guest_name.ilike(pat, escape="\\"),
            Conversation.reference.ilike(pat, escape="\\"), Conversation.subject.ilike(pat, escape="\\"),
            Conversation.user.has(or_(User.email.ilike(pat, escape="\\"), User.full_name.ilike(pat, escape="\\"))),
        ))
    start, end = parse_date(request.args.get("date_from")), parse_date(request.args.get("date_to"))
    if start:
        query = query.filter(Conversation.created_at >= start)
    if end:
        query = query.filter(Conversation.created_at < end + timedelta(days=1))
    query = query.order_by(Conversation.last_message_at.desc())

    page, per_page = page_args(default=25)
    total = query.count()
    rows = query.limit(per_page).offset((page - 1) * per_page).all()
    return ok({
        "items": _conversation_rows(rows), "page": page, "per_page": per_page, "total": total,
        "pages": max((total + per_page - 1) // per_page, 1),
    })


def _get_conversation(conversation_id):
    return Conversation.query.filter_by(id=conversation_id, deleted_at=None).first()


@bp.get("/api/admin/conversations/<int:conversation_id>")
@staff_api
def api_conversation(conversation_id):
    convo = _get_conversation(conversation_id)
    if not convo:
        return fail("Conversation not found.", 404)
    now = utcnow()
    for m in convo.messages:
        if m.is_inbound and m.read_at is None:
            m.read_at = now  # opening it counts as reading it
    db.session.commit()
    return ok({
        "id": convo.id, "reference": convo.reference, "source": convo.source, "subject": convo.subject,
        "status": convo.status, "is_archived": convo.is_archived,
        "contact_name": convo.contact_name, "contact_email": convo.contact_email,
        "contact_phone": convo.user.phone if convo.user else convo.guest_phone,
        "customer_id": convo.user_id, "created_at": iso(convo.created_at),
        "messages": [m.to_dict() for m in convo.messages],
        "email_configured": email_service.is_configured(),
    })


@bp.post("/api/admin/conversations/<int:conversation_id>/reply")
@staff_api
@rate_limit("60/hour", "admin_reply")
def api_reply(conversation_id):
    convo = _get_conversation(conversation_id)
    if not convo:
        return fail("Conversation not found.", 404)
    f = Fields(payload())
    f.text("body", "Reply", required=True, max_len=4000)
    if not f.ok:
        return fail("Write a reply first.", 422, f.errors)
    me = _me()

    msg = Message(conversation_id=convo.id, sender_id=me.id, sender_type="staff", body=f.clean["body"])
    db.session.add(msg)
    db.session.flush()
    now = utcnow()
    convo.last_message_at = now
    convo.is_archived = False
    if convo.status == "pending":
        convo.status = "in_progress"
    for m in convo.messages:
        if m.is_inbound and m.read_at is None:
            m.read_at = now

    if convo.source == "guest":
        msg.email_delivery = email_service.send_guest_reply(convo, msg)
    else:
        notify_user(convo.user_id, "message_reply", "New reply from the studio", f.clean["body"][:140], "/account/messages")
        msg.email_delivery = email_service.send_email(
            convo.contact_email, f"New reply from {get_settings().get('studio_name')}",
            f"Hi {convo.contact_name},\n\nYou have a new reply about \"{convo.subject}\". "
            f"Sign in to read it: {email_service.site_url('/account/messages')}",
        )
    log_activity("message_reply", "conversation", convo.id, convo.reference, me)
    db.session.commit()

    delivery = msg.email_delivery
    note = {
        "sent": "Reply saved and emailed.",
        "not_configured": "Reply saved, but it was NOT emailed because SMTP isn't configured.",
        "failed": "Reply saved, but the email failed to send. Check the mail settings and server log.",
    }.get(delivery, "Reply saved.")
    return ok({"message": msg.to_dict(), "email_delivery": delivery}, note, 201)


@bp.put("/api/admin/conversations/<int:conversation_id>")
@staff_api
def api_conversation_update(conversation_id):
    convo = _get_conversation(conversation_id)
    if not convo:
        return fail("Conversation not found.", 404)
    data = payload()
    me = _me()
    done = []
    if "status" in data:
        if data["status"] not in CONVERSATION_STATUSES:
            return fail("Unknown status.", 422)
        convo.status = data["status"]
        done.append(f"status={convo.status}")
    if "is_archived" in data:
        convo.is_archived = data["is_archived"] in (True, 1, "1", "true")
        done.append("archived" if convo.is_archived else "unarchived")
    if "is_read" in data:
        inbound = [m for m in convo.messages if m.is_inbound]
        if data["is_read"] in (True, 1, "1", "true"):
            for m in inbound:
                m.read_at = m.read_at or utcnow()
            done.append("read")
        elif inbound:
            inbound[-1].read_at = None  # only the latest one goes back to unread
            done.append("unread")
    if done:
        log_activity("conversation_update", "conversation", convo.id, f"{convo.reference}: {', '.join(done)}", me)
        db.session.commit()
    return ok({"id": convo.id, "status": convo.status, "is_archived": convo.is_archived}, "Saved.")


@bp.delete("/api/admin/conversations/<int:conversation_id>")
@admin_api
def api_conversation_delete(conversation_id):
    convo = _get_conversation(conversation_id)
    if not convo:
        return fail("Conversation not found.", 404)
    # keep open work safe: only finished or archived threads can be deleted, and it's a soft delete
    # that `flask purge-deleted` clears out after the retention period
    if convo.status != "resolved" and not convo.is_archived:
        return fail("Resolve or archive this enquiry before deleting it.", 409)
    convo.soft_delete()
    log_activity("conversation_deleted", "conversation", convo.id, convo.reference, _me())
    db.session.commit()
    return ok(message="Deleted. It's kept in the database for the retention period, then purged.")


# ---- customers ------------------------------------------------------------

def _customers():
    return (
        User.query.join(user_roles).join(Role)
        .filter(Role.name == ROLE_CUSTOMER, User.deleted_at.is_(None))
    )


@bp.get("/api/admin/customers")
@admin_api
def api_customers():
    query = _customers()
    q = request.args.get("q", "").strip()[:80]
    if q:
        pat = like_pattern(q)
        query = query.filter(or_(User.full_name.ilike(pat, escape="\\"), User.email.ilike(pat, escape="\\")))
    state = request.args.get("state")
    if state == "active":
        query = query.filter(User.is_active_account.is_(True))
    elif state == "suspended":
        query = query.filter(User.is_active_account.is_(False))
    query = query.order_by(User.created_at.desc())

    def row(u):
        data = u.to_dict()
        data["bookings"] = u.bookings.count()
        return data

    return ok(paged(query, row))


@bp.get("/api/admin/customers/<int:user_id>")
@admin_api
def api_customer(user_id):
    user = _customers().filter(User.id == user_id).first()
    if not user:
        return fail("Customer not found.", 404)
    data = user.to_dict()
    data["bookings"] = [b.to_dict() for b in user.bookings.order_by(Booking.created_at.desc())]
    convos = Conversation.query.filter(
        Conversation.deleted_at.is_(None),
        or_(Conversation.user_id == user.id, Conversation.guest_email == user.email),
    ).order_by(Conversation.created_at.desc()).all()
    data["enquiries"] = _conversation_rows(convos)
    return ok(data)  # no hashes or tokens, to_dict never includes them


@bp.put("/api/admin/customers/<int:user_id>")
@admin_api
def api_customer_update(user_id):
    user = _customers().filter(User.id == user_id).first()
    if not user:
        return fail("Customer not found.", 404)
    data = payload()
    if "is_active" not in data:
        return fail("Nothing to update.", 422)
    user.is_active_account = data["is_active"] in (True, 1, "1", "true")
    if user.is_active_account:
        user.reset_login_failures()
    log_activity(
        "customer_reactivated" if user.is_active_account else "customer_suspended", "user", user.id, user.email, _me()
    )
    db.session.commit()
    return ok(user.to_dict(), "Account activated." if user.is_active_account else "Account suspended.")


# ---- staff & roles (super admin) --------------------------------------------

@bp.get("/api/admin/staff")
@super_api
def api_staff():
    rows = (
        User.query.join(user_roles).join(Role)
        .filter(Role.name.in_(STAFF_ROLES), User.deleted_at.is_(None)).distinct().order_by(User.full_name).all()
    )
    return ok([u.to_dict() for u in rows])


@bp.post("/api/admin/staff")
@super_api
def api_staff_create():
    data = payload()
    f = Fields(data)
    f.text("full_name", "Full name", required=True, max_len=120, min_len=2)
    f.email()
    f.phone()
    f.choice("role", STAFF_ROLES, "Role")
    password = str(data.get("password") or "")
    problem = password_problem(password)
    if problem:
        f.error("password", problem)
    if not f.ok:
        return fail("Please fix the highlighted fields.", 422, f.errors)
    if User.query.filter_by(email=f.clean["email"]).first():
        return fail("That email is already registered.", 409, {"email": "Already in use."})
    user = User(full_name=f.clean["full_name"], email=f.clean["email"], phone=f.clean["phone"], email_verified=True)
    user.set_password(password)
    user.roles.append(get_role(f.clean["role"]))
    db.session.add(user)
    db.session.flush()
    log_activity("staff_created", "user", user.id, f"{user.email} as {f.clean['role']}", _me())
    db.session.commit()
    return ok(user.to_dict(), "Staff account created.", 201)


@bp.put("/api/admin/staff/<int:user_id>")
@super_api
def api_staff_update(user_id):
    user = User.query.filter_by(id=user_id, deleted_at=None).first()
    if not user or not user.is_staff_member:
        return fail("Staff member not found.", 404)
    me = _me()
    if user.id == me.id:
        return fail("You can't change your own role or access. Ask another super admin.", 409)
    data = payload()
    done = []
    if "role" in data:
        if data["role"] not in STAFF_ROLES:
            return fail("Unknown role.", 422)
        user.roles = [get_role(data["role"])]
        done.append(f"role={data['role']}")
    if "is_active" in data:
        user.is_active_account = data["is_active"] in (True, 1, "1", "true")
        done.append("active" if user.is_active_account else "deactivated")
    if data.get("password"):
        problem = password_problem(str(data["password"]))
        if problem:
            return fail(problem, 422, {"password": problem})
        user.set_password(str(data["password"]))
        done.append("password reset")
    if done:
        log_activity("staff_updated", "user", user.id, f"{user.email}: {', '.join(done)}", me)
        db.session.commit()
    return ok(user.to_dict(), "Saved.")


# ---- notifications (staff) --------------------------------------------------

@bp.get("/api/admin/notifications")
@staff_api
def api_notifications():
    rows = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(30).all()
    return ok({
        "items": [n.to_dict() for n in rows],
        "unread": Notification.query.filter_by(user_id=current_user.id, is_read=False).count(),
    })


@bp.post("/api/admin/notifications/read")
@staff_api
def api_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return ok(message="Marked as read.")


# ---- activity log -----------------------------------------------------------

@bp.get("/api/admin/activity-logs")
@admin_api
def api_logs():
    query = ActivityLog.query.options(joinedload(ActivityLog.user))
    action = request.args.get("action", "").strip()
    if action:
        query = query.filter(ActivityLog.action == action)
    q = request.args.get("q", "").strip()[:80]
    if q:
        pat = like_pattern(q)
        query = query.filter(or_(
            ActivityLog.detail.ilike(pat, escape="\\"), ActivityLog.actor_label.ilike(pat, escape="\\"),
            ActivityLog.user.has(User.email.ilike(pat, escape="\\")),
        ))
    query = query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
    result = paged(query, lambda a: a.to_dict(), default=30)
    result["actions"] = sorted(a for (a,) in db.session.query(ActivityLog.action).distinct())
    return ok(result)


# ---- settings ---------------------------------------------------------------

TEXT_LIMITS = {
    "studio_name": 80, "tagline": 160, "address": 300, "working_hours": 200, "hero_headline": 200,
    "hero_subtext": 500, "philosophy_text": 1000, "about_story": 2000, "mission": 600, "vision": 600,
    "footer_text": 300, "currency_symbol": 4,
}
URL_KEYS = ("instagram_url", "facebook_url", "pinterest_url", "linkedin_url")
NUMBER_KEYS = ("stat_years", "stat_projects", "stat_clients", "stat_awards")
MAP_PREFIX = "https://www.google.com/maps/embed"
HIDDEN_KEYS = {"logo"}  # changed through the upload endpoint only


def _validate_settings(data):
    clean, errors = {}, {}
    for key, raw in data.items():
        if key not in DEFAULT_SETTINGS or key in HIDDEN_KEYS:
            continue
        value = str(raw if raw is not None else "").strip()
        if key in TEXT_LIMITS:
            if len(value) > TEXT_LIMITS[key]:
                errors[key] = f"Keep this under {TEXT_LIMITS[key]} characters."
            elif key in ("studio_name", "hero_headline") and not value:
                errors[key] = "This can't be empty."
        elif key == "contact_email":
            value = valid_email(value) or ""
            if not value:
                errors[key] = "Enter a valid email address."
        elif key == "contact_phone":
            if value and not valid_phone(value):
                errors[key] = "Enter a valid phone number."
        elif key == "whatsapp_number":
            digits = "".join(ch for ch in value if ch.isdigit())
            if value and not (8 <= len(digits) <= 15):
                errors[key] = "Enter the number with country code, e.g. 919876543210."
            value = digits
        elif key in URL_KEYS:
            if value and not (value.startswith("https://") or value.startswith("http://")):
                errors[key] = "Links must start with https://"
            elif len(value) > 300:
                errors[key] = "Link is too long."
        elif key == "map_embed_url":
            if value and not value.startswith(MAP_PREFIX):
                errors[key] = f"Use the embed link from Google Maps (starts with {MAP_PREFIX})."
            elif len(value) > 1000:
                errors[key] = "Link is too long."
        elif key in NUMBER_KEYS:
            if not value.isdigit() or len(value) > 6:
                errors[key] = "Enter a whole number."
        elif key == "booking_slot_times":
            times = [parse_time(p.strip()) for p in value.split(",") if p.strip()]
            if not times or any(t is None for t in times):
                errors[key] = "Use 24-hour times separated by commas, e.g. 10:00,11:30,14:00"
            else:
                value = ",".join(sorted({t.strftime("%H:%M") for t in times}))
        elif key == "booking_closed_weekdays":
            parts = [p.strip() for p in value.split(",") if p.strip()]
            if any(not p.isdigit() or int(p) > 6 for p in parts):
                errors[key] = "Use numbers 0 (Mon) to 6 (Sun), comma separated."
            else:
                value = ",".join(parts)
        elif key in ("booking_days_ahead", "booking_min_notice_days"):
            top = 365 if key == "booking_days_ahead" else 30
            low = 7 if key == "booking_days_ahead" else 0
            if not value.isdigit() or not (low <= int(value) <= top):
                errors[key] = f"Enter a number between {low} and {top}."
        elif key == "studio_timezone":
            try:
                from zoneinfo import ZoneInfo
                ZoneInfo(value)
            except Exception:
                errors[key] = "Unknown timezone, e.g. Asia/Kolkata."
        clean[key] = value
    return clean, errors


@bp.get("/api/admin/settings")
@admin_api
def api_settings():
    return ok(get_settings())


@bp.put("/api/admin/settings")
@admin_api
def api_settings_update():
    clean, errors = _validate_settings(payload())
    if errors:
        return fail("Some settings need attention.", 422, errors)
    changed = []
    for key, value in clean.items():
        row = db.session.get(Setting, key)
        if row is None:
            db.session.add(Setting(key=key, value=value))
            changed.append(key)
        elif row.value != value:
            row.value = value
            changed.append(key)
    if changed:
        log_activity("settings_update", detail=", ".join(changed), user=_me())
    db.session.commit()
    invalidate_settings_cache()
    return ok(get_settings(), "Settings saved." if changed else "Nothing changed.")


@bp.post("/api/admin/settings/logo")
@admin_api
def api_logo():
    try:
        name = save_image(request.files.get("logo"), keep_alpha=True, max_dimension=800)
    except UploadError as err:
        return fail(str(err), 422)
    old = get_settings().get("logo")
    row = db.session.get(Setting, "logo")
    if row is None:
        db.session.add(Setting(key="logo", value=name))
    else:
        row.value = name
    log_activity("settings_update", detail="logo", user=_me())
    db.session.commit()
    delete_image(old)
    invalidate_settings_cache()
    return ok({"logo": name}, "Logo updated.")
