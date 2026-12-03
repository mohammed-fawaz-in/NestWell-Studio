from flask import Blueprint
from flask_login import current_user

from ..extensions import db
from ..models import Conversation, ConversationParticipant, Message, new_enquiry_reference
from ..services import email_service
from ..services.notification_service import notify_staff
from ..utils.http import fail, ok, payload
from ..utils.security import rate_limit
from ..utils.validation import Fields

bp = Blueprint("messages", __name__)


@bp.post("/api/enquiries")
@rate_limit("5/hour", "enquiry_hour")
@rate_limit("15/day", "enquiry_day")
def api_enquiry():
    """Guest enquiry. Only email and message are required, no account needed."""
    data = payload()
    if data.get("website"):  # honeypot
        return ok({"reference": "ENQ-XXXXXXXX"}, "Message received.", 201)

    customer = current_user._get_current_object() if current_user.is_authenticated and current_user.is_customer else None
    if customer and not data.get("email"):
        data["email"] = customer.email

    f = Fields(data)
    f.email()
    f.text("message", "Message", required=True, min_len=10, max_len=4000)
    f.text("name", "Name", max_len=120)
    f.phone()
    f.text("subject", "Subject", max_len=200)
    if not f.ok:
        return fail("Please fix the highlighted fields.", 422, f.errors)
    c = f.clean

    convo = Conversation(
        reference=_unique_ref(),
        source="customer" if customer else "guest",
        user_id=customer.id if customer else None,
        guest_name=c["name"], guest_email=c["email"], guest_phone=c["phone"],
        subject=c["subject"] or "General enquiry",
        status="pending",
    )
    db.session.add(convo)
    db.session.flush()
    if customer:
        db.session.add(ConversationParticipant(conversation_id=convo.id, user_id=customer.id, role="customer"))
    db.session.add(Message(
        conversation_id=convo.id, sender_id=customer.id if customer else None,
        sender_type="customer" if customer else "guest", body=c["message"],
    ))
    notify_staff(
        "enquiry_new", f"New enquiry {convo.reference}",
        f"{convo.contact_name} ({convo.contact_email}): {c['message'][:140]}", f"/admin/messages?open={convo.id}",
    )
    db.session.commit()

    ack = email_service.send_enquiry_ack(convo)
    return ok(
        {"reference": convo.reference, "acknowledgement_email": ack},
        "Message received.", 201,
    )


def _unique_ref():
    while True:
        ref = new_enquiry_reference()
        if not Conversation.query.filter_by(reference=ref).first():
            return ref
