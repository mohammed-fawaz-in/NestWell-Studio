import secrets

from ..extensions import db
from .base import SoftDeleteMixin, iso, utcnow

CONVERSATION_STATUSES = ("pending", "in_progress", "resolved")
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_enquiry_reference() -> str:
    return "ENQ-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))


class Conversation(SoftDeleteMixin, db.Model):
    """One thread. Guest enquiries have no user_id; the guest's contact details live on the thread."""

    __tablename__ = "conversations"
    __table_args__ = (
        db.CheckConstraint("status in ('pending','in_progress','resolved')", name="ck_conversation_status"),
        db.CheckConstraint("source in ('guest','customer')", name="ck_conversation_source"),
    )

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), nullable=False, unique=True, index=True)
    source = db.Column(db.String(10), nullable=False, default="guest", index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    guest_name = db.Column(db.String(120))
    guest_email = db.Column(db.String(255), index=True)
    guest_phone = db.Column(db.String(32))
    subject = db.Column(db.String(200))
    status = db.Column(db.String(12), nullable=False, default="pending", index=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    last_message_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", foreign_keys=[user_id])
    participants = db.relationship("ConversationParticipant", backref="conversation", cascade="all, delete-orphan")
    messages = db.relationship(
        "Message", backref="conversation", cascade="all, delete-orphan",
        order_by="Message.created_at, Message.id",
    )

    @property
    def contact_email(self):
        return self.user.email if self.user else self.guest_email

    @property
    def contact_name(self):
        return self.user.full_name if self.user else (self.guest_name or "Guest")


class ConversationParticipant(db.Model):
    """Who may read a thread. Customers can only open threads they participate in."""

    __tablename__ = "conversation_participants"
    __table_args__ = (db.UniqueConstraint("conversation_id", "user_id", name="uq_conversation_participant"),)

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(10), nullable=False, default="customer")  # customer | staff
    joined_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    user = db.relationship("User")


class Message(db.Model):
    __tablename__ = "messages"
    __table_args__ = (
        db.CheckConstraint("sender_type in ('guest','customer','staff')", name="ck_message_sender_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    sender_type = db.Column(db.String(10), nullable=False)
    body = db.Column(db.Text, nullable=False)
    email_delivery = db.Column(db.String(20))  # sent | not_configured | failed (staff replies to guests only)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    read_at = db.Column(db.DateTime)  # read by the *other* side
    sender = db.relationship("User")

    @property
    def is_inbound(self) -> bool:
        """True when the message was written by the visitor/customer (i.e. it is for staff to read)."""
        return self.sender_type in ("guest", "customer")

    def to_dict(self):
        return {
            "id": self.id,
            "sender_type": self.sender_type,
            "sender_name": (self.sender.full_name if self.sender else None)
            or (self.conversation.guest_name if self.sender_type == "guest" else None)
            or ("Studio" if self.sender_type == "staff" else "Guest"),
            "body": self.body,
            "created_at": iso(self.created_at),
            "read_at": iso(self.read_at),
            "email_delivery": self.email_delivery,
        }
