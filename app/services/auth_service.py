from flask import current_app, session
from flask_login import login_user
from werkzeug.security import check_password_hash

from ..extensions import db
from ..models import DUMMY_HASH, Role, ROLE_DESCRIPTIONS, User
from ..models.base import utcnow
from .notification_service import log_activity

BAD_LOGIN = "Incorrect email or password."


def get_role(name):
    role = Role.query.filter_by(name=name).first()
    if not role:
        role = Role(name=name, description=ROLE_DESCRIPTIONS.get(name))
        db.session.add(role)
        db.session.flush()
    return role


def ensure_roles():
    for name in ROLE_DESCRIPTIONS:
        get_role(name)
    db.session.commit()


def sign_in(email, password, remember=False, staff=False):
    """Returns (user, error). `staff` picks which door is being used, customers can't use the admin one."""
    cfg = current_app.config
    user = User.query.filter_by(email=email, deleted_at=None).first()

    if user is None:
        check_password_hash(DUMMY_HASH, password)  # keep timing similar to a real lookup
        log_activity("login_failed", detail="unknown email", actor_label=email)
        db.session.commit()
        return None, BAD_LOGIN

    if user.is_locked:
        log_activity("login_blocked", detail="account locked", user=user)
        db.session.commit()
        return None, "Too many failed attempts. Please try again in a few minutes."

    if not user.check_password(password):
        user.register_failed_login(cfg["MAX_FAILED_LOGINS"], cfg["LOCKOUT_MINUTES"])
        log_activity("login_failed", detail="wrong password", user=user)
        db.session.commit()
        return None, BAD_LOGIN

    if user.is_staff_member != staff:
        log_activity("login_failed", detail="wrong login portal", user=user)
        db.session.commit()
        return None, BAD_LOGIN

    if not user.is_active:
        return None, "This account has been suspended. Please contact the studio."

    user.reset_login_failures()
    user.last_login_at = utcnow()
    log_activity("login", user=user)
    db.session.commit()

    session.clear()  # fresh session id on login
    login_user(user, remember=remember)
    session.permanent = True
    return user, None
