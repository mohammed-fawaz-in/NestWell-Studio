from ..extensions import db
from ..models import ActivityLog, Notification, User
from ..models.user import STAFF_ROLES, Role, user_roles
from ..utils.security import client_ip
from . import email_service


def notify_user(user_id, kind, title, body=None, link=None):
    if not user_id:
        return None
    note = Notification(user_id=user_id, kind=kind, title=title[:200], body=(body or "")[:500] or None, link=link)
    db.session.add(note)
    return note


def notify_staff(kind, title, body=None, link=None, email=True):
    staff = (
        User.query.join(user_roles).join(Role)
        .filter(Role.name.in_(STAFF_ROLES), User.is_active_account.is_(True), User.deleted_at.is_(None))
        .distinct().all()
    )
    for person in staff:
        notify_user(person.id, kind, title, body, link)
    if email:
        email_service.send_staff_alert(title, body or title)


def log_activity(action, entity_type=None, entity_id=None, detail=None, user=None, actor_label=None):
    """Adds a log row to the session. The caller commits so it lands with the change it describes."""
    try:
        ip = client_ip()
    except RuntimeError:  # no request (cli)
        ip = None
    db.session.add(
        ActivityLog(
            user_id=user.id if user else None, actor_label=actor_label, action=action,
            entity_type=entity_type, entity_id=entity_id, detail=(detail or "")[:500] or None, ip_address=ip,
        )
    )
