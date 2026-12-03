from flask import Blueprint, current_app, redirect, render_template, request, url_for
from flask_login import current_user, logout_user

from ..extensions import db
from ..models import ROLE_CUSTOMER, EmailVerificationToken, PasswordResetToken, User
from ..models.base import utcnow
from ..services import email_service
from ..services.auth_service import get_role, sign_in
from ..services.notification_service import log_activity
from ..utils.http import fail, ok, payload
from ..utils.security import rate_limit, safe_next
from ..utils.validation import Fields, password_problem

bp = Blueprint("auth", __name__)


# ---- pages ------------------------------------------------------------

@bp.get("/login")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("customer.dashboard" if current_user.is_customer else "admin.dashboard"))
    return render_template("auth/login.html", next=safe_next(request.args.get("next"), ""))


@bp.get("/register")
def register():
    if current_user.is_authenticated:
        return redirect(url_for("customer.dashboard"))
    return render_template("auth/register.html")


@bp.get("/forgot-password")
def forgot_page():
    return render_template("auth/forgot.html")


@bp.get("/reset-password/<token>")
def reset_page(token):
    valid = PasswordResetToken.lookup(token) is not None
    return render_template("auth/reset.html", token=token, valid=valid)


@bp.get("/verify-email/<token>")
def verify_email(token):
    record = EmailVerificationToken.lookup(token)
    if not record:
        return render_template("auth/verify.html", success=False)
    taken = User.query.filter(User.email == record.email, User.id != record.user_id).first()
    if taken:
        return render_template("auth/verify.html", success=False, taken=True)
    record.user.email = record.email
    record.user.email_verified = True
    record.used_at = utcnow()
    log_activity("email_verified", "user", record.user_id, user=record.user)
    db.session.commit()
    return render_template("auth/verify.html", success=True)


# ---- api --------------------------------------------------------------

@bp.post("/api/auth/register")
@rate_limit("10/hour", "register")
def api_register():
    data = payload()
    if data.get("website"):  # honeypot, real people never see this field
        return ok(message="Account created.", status=201)

    f = Fields(data)
    f.text("full_name", "Full name", required=True, max_len=120, min_len=2)
    f.email()
    f.phone()
    password = str(data.get("password") or "")
    problem = password_problem(password)
    if problem:
        f.error("password", problem)
    if password != str(data.get("confirm_password") or ""):
        f.error("confirm_password", "Passwords don't match.")
    if not f.ok:
        return fail("Please fix the highlighted fields.", 422, f.errors)

    if User.query.filter_by(email=f.clean["email"]).first():
        return fail("An account with this email already exists. Try signing in.", 409, {"email": "Already registered."})

    user = User(full_name=f.clean["full_name"], email=f.clean["email"], phone=f.clean["phone"])
    user.set_password(password)
    user.roles.append(get_role(ROLE_CUSTOMER))
    db.session.add(user)
    db.session.flush()

    raw = EmailVerificationToken.issue(user, current_app.config["EMAIL_VERIFY_HOURS"], email=user.email)
    log_activity("customer_registered", "user", user.id, user=user)
    db.session.commit()
    delivery = email_service.send_verification(user, raw, user.email)

    sign_in(user.email, password, remember=False, staff=False)
    return ok(
        {"redirect": url_for("customer.dashboard"), "verification_email": delivery},
        "Account created.", 201,
    )


@bp.post("/api/auth/login")
@rate_limit("20/hour", "login")
def api_login():
    data = payload()
    f = Fields(data)
    f.email()
    password = str(data.get("password") or "")
    if not f.ok or not password:
        return fail("Enter your email and password.", 422)
    user, error = sign_in(f.clean["email"], password, remember=bool(data.get("remember")), staff=False)
    if error:
        return fail(error, 401)
    target = safe_next(data.get("next"), url_for("customer.dashboard"))
    return ok({"redirect": target, "user": user.to_dict()})


@bp.post("/api/auth/logout")
def api_logout():
    if current_user.is_authenticated:
        log_activity("logout", user=current_user._get_current_object())
        db.session.commit()
    logout_user()
    return ok(message="Signed out.")


@bp.post("/api/auth/forgot-password")
@rate_limit("5/hour", "forgot")
def api_forgot():
    f = Fields(payload())
    f.email()
    if not f.ok:
        return fail("Please enter a valid email address.", 422, f.errors)
    user = User.query.filter_by(email=f.clean["email"], deleted_at=None).first()
    if user and user.is_active:
        raw = PasswordResetToken.issue(user, current_app.config["PASSWORD_RESET_HOURS"])
        log_activity("password_reset_requested", user=user)
        db.session.commit()
        email_service.send_password_reset(user, raw)
    # same answer either way so nobody can probe which emails have accounts
    return ok(message="If that email has an account, a reset link is on its way.")


@bp.post("/api/auth/reset-password")
@rate_limit("10/hour", "reset")
def api_reset():
    data = payload()
    password = str(data.get("password") or "")
    problem = password_problem(password)
    if problem:
        return fail(problem, 422, {"password": problem})
    if password != str(data.get("confirm_password") or ""):
        return fail("Passwords don't match.", 422, {"confirm_password": "Passwords don't match."})
    record = PasswordResetToken.lookup(str(data.get("token") or ""))
    if not record:
        return fail("This reset link is invalid or has expired. Please request a new one.", 400)
    user = record.user
    user.set_password(password)
    user.reset_login_failures()
    record.used_at = utcnow()
    log_activity("password_reset", user=user)
    db.session.commit()
    return ok({"redirect": url_for("auth.login")}, "Password updated. You can sign in now.")


@bp.post("/api/auth/resend-verification")
@rate_limit("3/hour", "resend_verify")
def api_resend():
    if not current_user.is_authenticated:
        return fail("Please sign in first.", 401)
    if current_user.email_verified:
        return ok(message="Your email is already verified.")
    if not email_service.is_configured():
        return fail("Email isn't configured on this server yet, so verification emails can't be sent.", 503)
    raw = EmailVerificationToken.issue(current_user, current_app.config["EMAIL_VERIFY_HOURS"], email=current_user.email)
    db.session.commit()
    result = email_service.send_verification(current_user, raw, current_user.email)
    if result != "sent":
        return fail("We couldn't send the email. Please try again later.", 502)
    return ok(message="Verification email sent.")
