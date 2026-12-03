from flask import Blueprint, current_app, render_template
from flask_login import current_user
from sqlalchemy import func

from ..extensions import db
from ..models import (
    Appointment, Booking, Conversation, ConversationParticipant, EmailVerificationToken, Message,
    Notification, Project, SavedProject, User,
)
from ..models.base import iso, utcnow
from ..services import booking_service as bs
from ..services import email_service
from ..services.notification_service import log_activity, notify_staff
from ..utils.http import fail, ok, payload
from ..utils.security import customer_api, customer_page, rate_limit
from ..utils.validation import Fields, password_problem

bp = Blueprint("customer", __name__)


# ---- pages ------------------------------------------------------------

@bp.get("/account")
@customer_page
def dashboard():
    return render_template("customer/dashboard.html")


@bp.get("/account/bookings")
@customer_page
def bookings_page():
    return render_template("customer/bookings.html")


@bp.get("/account/messages")
@customer_page
def messages_page():
    return render_template("customer/messages.html")


@bp.get("/account/saved")
@customer_page
def saved_page():
    return render_template("customer/saved.html")


@bp.get("/account/profile")
@customer_page
def profile_page():
    return render_template("customer/profile.html")


@bp.get("/account/notifications")
@customer_page
def notifications_page():
    return render_template("customer/notifications.html")


# ---- helpers ------------------------------------------------------------

def _me():
    return current_user._get_current_object()


def _my_conversations():
    return (
        Conversation.query.join(ConversationParticipant)
        .filter(ConversationParticipant.user_id == current_user.id, Conversation.deleted_at.is_(None))
    )


def _unread_by_conversation(ids):
    if not ids:
        return {}
    rows = (
        db.session.query(Message.conversation_id, func.count(Message.id))
        .filter(Message.conversation_id.in_(ids), Message.sender_type == "staff", Message.read_at.is_(None))
        .group_by(Message.conversation_id).all()
    )
    return dict(rows)


def _summaries(convos):
    ids = [c.id for c in convos]
    unread = _unread_by_conversation(ids)
    last = {}
    if ids:
        newest = db.session.query(func.max(Message.id)).filter(Message.conversation_id.in_(ids)).group_by(Message.conversation_id)
        for m in Message.query.filter(Message.id.in_(newest)):
            last[m.conversation_id] = m
    return [
        {
            "id": c.id, "reference": c.reference, "subject": c.subject, "status": c.status,
            "unread": unread.get(c.id, 0),
            "last_message_at": iso(c.last_message_at),
            "preview": (last[c.id].body[:120] if c.id in last else ""),
            "last_from": last[c.id].sender_type if c.id in last else None,
        }
        for c in convos
    ]


def _my_booking(booking_id):
    return Booking.query.filter_by(id=booking_id, user_id=current_user.id).first()


# ---- dashboard ----------------------------------------------------------

@bp.get("/api/customer/dashboard")
@customer_api
def api_dashboard():
    mine = Booking.query.filter_by(user_id=current_user.id)
    today = bs.studio_today()
    upcoming = (
        mine.join(Appointment).filter(
            Appointment.slot_date >= today, Appointment.is_active.is_(True),
            Booking.status.in_(("pending", "confirmed", "in_progress")),
        ).order_by(Appointment.slot_date, Appointment.slot_time).limit(5).all()
    )
    convos = _my_conversations().order_by(Conversation.last_message_at.desc()).limit(5).all()
    notes = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(6).all()
    return ok({
        "name": current_user.first_name,
        "email_verified": current_user.email_verified,
        "total_bookings": mine.count(),
        "upcoming_count": len(upcoming),
        "pending_enquiries": _my_conversations().filter(Conversation.status == "pending").count(),
        "unread_messages": sum(_unread_by_conversation([c.id for c in _my_conversations()]).values()),
        "upcoming": [b.to_dict() for b in upcoming],
        "conversations": _summaries(convos),
        "notifications": [n.to_dict() for n in notes],
    })


# ---- profile ------------------------------------------------------------

@bp.get("/api/customer/profile")
@customer_api
def api_profile():
    return ok(current_user.to_dict())


@bp.put("/api/customer/profile")
@customer_api
def api_profile_update():
    f = Fields(payload())
    f.text("full_name", "Full name", required=True, max_len=120, min_len=2)
    f.phone()
    f.text("bio", "About you", max_len=500)
    if not f.ok:
        return fail("Please fix the highlighted fields.", 422, f.errors)
    me = _me()
    me.full_name, me.phone, me.bio = f.clean["full_name"], f.clean["phone"], f.clean["bio"]
    log_activity("profile_updated", "user", me.id, user=me)
    db.session.commit()
    return ok(me.to_dict(), "Profile saved.")


@bp.post("/api/customer/password")
@customer_api
@rate_limit("10/hour", "change_password")
def api_password():
    data = payload()
    me = _me()
    if not me.check_password(str(data.get("current_password") or "")):
        return fail("Your current password is wrong.", 422, {"current_password": "Incorrect password."})
    new = str(data.get("new_password") or "")
    problem = password_problem(new)
    if problem:
        return fail(problem, 422, {"new_password": problem})
    if new != str(data.get("confirm_password") or ""):
        return fail("Passwords don't match.", 422, {"confirm_password": "Passwords don't match."})
    me.set_password(new)
    log_activity("password_changed", "user", me.id, user=me)
    db.session.commit()
    return ok(message="Password updated.")


@bp.post("/api/customer/email")
@customer_api
@rate_limit("5/hour", "change_email")
def api_email_change():
    """Email only changes after the new address is confirmed, so a typo can't lock someone out."""
    f = Fields(payload())
    f.email("new_email", "New email")
    if not f.ok:
        return fail("Please enter a valid email address.", 422, f.errors)
    me = _me()
    new = f.clean["new_email"]
    if new == me.email:
        return fail("That is already your email address.", 422, {"new_email": "Same as current."})
    if User.query.filter_by(email=new).first():
        return fail("That email is already in use.", 409, {"new_email": "Already in use."})
    if not email_service.is_configured():
        return fail("Changing email needs verification, and email isn't configured on this server yet.", 503)
    raw = EmailVerificationToken.issue(me, current_app.config["EMAIL_VERIFY_HOURS"], email=new)
    db.session.commit()
    if email_service.send_verification(me, raw, new) != "sent":
        return fail("We couldn't send the verification email. Please try again later.", 502)
    return ok(message=f"We've sent a confirmation link to {new}. Your email changes once you open it.")


# ---- bookings -----------------------------------------------------------

@bp.get("/api/customer/bookings")
@customer_api
def api_bookings():
    rows = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).all()
    return ok([b.to_dict() for b in rows])


@bp.get("/api/customer/bookings/<int:booking_id>")
@customer_api
def api_booking(booking_id):
    booking = _my_booking(booking_id)
    if not booking:
        return fail("Booking not found.", 404)  # same answer for "not yours" and "doesn't exist"
    data = booking.to_dict()
    data["history"] = [h.to_dict() for h in booking.history]
    data["requests"] = [r.to_dict() for r in booking.change_requests]
    return ok(data)


@bp.post("/api/customer/bookings/<int:booking_id>/request-change")
@customer_api
@rate_limit("20/hour", "customer_change")
def api_request_change(booking_id):
    booking = _my_booking(booking_id)
    if not booking:
        return fail("Booking not found.", 404)
    f = Fields(payload())
    kind = f.choice("kind", ("cancel", "reschedule"), "Request type")
    f.text("message", "Message", max_len=1000)
    day = f.date("preferred_date", "Preferred date", required=False)
    slot = f.time("preferred_time", "Preferred time", required=False)
    if not f.ok:
        return fail("Please check the form.", 422, f.errors)
    try:
        bs.request_change(booking, _me(), kind, day, slot, f.clean["message"])
        db.session.commit()
    except bs.BookingError as err:
        db.session.rollback()
        return fail(err.message, err.status, {err.field: err.message} if err.field else None)
    return ok(message="Request sent. We'll update you here and by email.")


# ---- messages -----------------------------------------------------------

@bp.get("/api/customer/messages")
@customer_api
def api_conversations():
    convos = _my_conversations().order_by(Conversation.last_message_at.desc()).all()
    summaries = _summaries(convos)
    return ok({"conversations": summaries, "unread_total": sum(s["unread"] for s in summaries)})


@bp.get("/api/customer/messages/<int:conversation_id>")
@customer_api
def api_conversation(conversation_id):
    convo = _my_conversations().filter(Conversation.id == conversation_id).first()
    if not convo:
        return fail("Conversation not found.", 404)
    now = utcnow()
    changed = False
    for m in convo.messages:
        if m.sender_type == "staff" and m.read_at is None:
            m.read_at = now  # the customer has now seen it
            changed = True
    if changed:
        db.session.commit()
    return ok({
        "id": convo.id, "reference": convo.reference, "subject": convo.subject, "status": convo.status,
        "messages": [m.to_dict() for m in convo.messages],
    })


@bp.post("/api/customer/messages")
@customer_api
@rate_limit("40/hour", "customer_message")
def api_send_message():
    data = payload()
    f = Fields(data)
    f.text("body", "Message", required=True, max_len=4000)
    f.integer("conversation_id", "Conversation", minimum=1)
    f.text("subject", "Subject", max_len=200)
    if not f.ok:
        return fail("Please write a message first.", 422, f.errors)
    me = _me()

    if f.clean["conversation_id"]:
        convo = _my_conversations().filter(Conversation.id == f.clean["conversation_id"]).first()
        if not convo:
            return fail("Conversation not found.", 404)
        if convo.status == "resolved":
            convo.status = "pending"  # a new reply reopens it
        convo.is_archived = False
    else:
        from .messages import _unique_ref

        convo = Conversation(
            reference=_unique_ref(), source="customer", user_id=me.id,
            subject=f.clean["subject"] or "General enquiry", status="pending",
        )
        db.session.add(convo)
        db.session.flush()
        db.session.add(ConversationParticipant(conversation_id=convo.id, user_id=me.id, role="customer"))

    msg = Message(conversation_id=convo.id, sender_id=me.id, sender_type="customer", body=f.clean["body"])
    convo.last_message_at = utcnow()
    db.session.add(msg)
    notify_staff(
        "message_new", f"New message from {me.full_name}", f.clean["body"][:140],
        f"/admin/messages?open={convo.id}",
    )
    db.session.commit()
    return ok({"conversation_id": convo.id, "message": msg.to_dict()}, "Message sent.", 201)


# ---- notifications ------------------------------------------------------

@bp.get("/api/customer/notifications")
@customer_api
def api_notifications():
    rows = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(50).all()
    return ok({
        "items": [n.to_dict() for n in rows],
        "unread": Notification.query.filter_by(user_id=current_user.id, is_read=False).count(),
    })


@bp.post("/api/customer/notifications/read")
@customer_api
def api_notifications_read():
    data = payload()
    query = Notification.query.filter_by(user_id=current_user.id, is_read=False)
    ids = data.get("ids")
    if isinstance(ids, list) and ids:
        query = query.filter(Notification.id.in_([int(i) for i in ids if str(i).isdigit()]))
    query.update({"is_read": True}, synchronize_session=False)
    db.session.commit()
    return ok(message="Marked as read.")


# ---- saved projects -----------------------------------------------------

@bp.get("/api/customer/saved-projects")
@customer_api
def api_saved():
    rows = (
        SavedProject.query.join(Project).filter(Project.deleted_at.is_(None), Project.is_published.is_(True),
                                                SavedProject.user_id == current_user.id)
        .order_by(SavedProject.created_at.desc()).all()
    )
    ids = {r.project_id for r in rows}
    return ok([r.project.to_dict(saved_ids=ids) for r in rows])


@bp.post("/api/customer/saved-projects")
@customer_api
def api_save():
    f = Fields(payload())
    pid = f.integer("project_id", "Project", required=True, minimum=1)
    if not f.ok:
        return fail("Choose a project to save.", 422, f.errors)
    project = Project.query.filter_by(id=pid, is_published=True, deleted_at=None).first()
    if not project:
        return fail("Project not found.", 404)
    if not SavedProject.query.filter_by(user_id=current_user.id, project_id=pid).first():
        db.session.add(SavedProject(user_id=current_user.id, project_id=pid))
        db.session.commit()
    return ok({"project_id": pid, "saved": True}, "Saved to your collection.", 201)


@bp.delete("/api/customer/saved-projects/<int:project_id>")
@customer_api
def api_unsave(project_id):
    SavedProject.query.filter_by(user_id=current_user.id, project_id=project_id).delete()
    db.session.commit()
    return ok({"project_id": project_id, "saved": False}, "Removed from your collection.")
