from ..extensions import db
from .base import iso, utcnow


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (db.Index("ix_notifications_user_read", "user_id", "is_read"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind = db.Column(db.String(40), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.String(500))
    link = db.Column(db.String(300))
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    def to_dict(self):
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "body": self.body,
            "link": self.link, "is_read": self.is_read, "created_at": iso(self.created_at),
        }


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    actor_label = db.Column(db.String(255))  # e.g. the email typed in a failed login
    action = db.Column(db.String(60), nullable=False, index=True)
    entity_type = db.Column(db.String(40))
    entity_id = db.Column(db.Integer)
    detail = db.Column(db.String(500))
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    user = db.relationship("User")

    def to_dict(self):
        return {
            "id": self.id, "action": self.action, "entity_type": self.entity_type,
            "entity_id": self.entity_id, "detail": self.detail, "ip_address": self.ip_address,
            "actor": (self.user.full_name if self.user else None) or self.actor_label or "System",
            "actor_email": self.user.email if self.user else None,
            "created_at": iso(self.created_at),
        }
