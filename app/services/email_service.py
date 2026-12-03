import logging

from flask import current_app, request
from flask_mail import Message as MailMessage

from ..extensions import mail
from ..models import get_setting

log = logging.getLogger(__name__)


def is_configured():
    cfg = current_app.config
    return bool(cfg.get("MAIL_SERVER") and (cfg.get("MAIL_DEFAULT_SENDER") or cfg.get("MAIL_USERNAME")))


def site_url(path=""):
    base = current_app.config.get("APP_BASE_URL")
    if not base:
        base = request.url_root.rstrip("/")  # fine locally; set APP_BASE_URL in production
    return base + path


def send_email(to, subject, body, reply_to=None):
    """Returns 'sent', 'not_configured' or 'failed'. Never raises, a dead SMTP server shouldn't break a form."""
    if not to:
        return "failed"
    subject = " ".join(str(subject).split())  # no newlines in headers
    if not is_configured():
        if current_app.config.get("LOG_EMAIL_BODIES"):
            log.info("SMTP not configured, email NOT sent.\n  to: %s\n  subject: %s\n%s", to, subject, body)
        else:
            log.info("SMTP not configured, email to %s not sent (%s)", to, subject)
        return "not_configured"
    try:
        mail.send(MailMessage(subject=subject, recipients=[to], body=body, reply_to=reply_to))
        return "sent"
    except Exception:
        log.exception("could not send email to %s", to)
        return "failed"


def _studio():
    return get_setting("studio_name", "the studio")


def _sign_off():
    return f"\n\n{_studio()}\n{get_setting('contact_email', '')}\n{get_setting('contact_phone', '')}".rstrip()


def send_enquiry_ack(conversation):
    body = (
        f"Hi {conversation.guest_name or 'there'},\n\n"
        f"Thanks for getting in touch. We've received your message and will reply by email, usually within "
        f"one or two working days.\n\n"
        f"Your reference is {conversation.reference}. Quote it if you write to us again."
        f"{_sign_off()}"
    )
    return send_email(conversation.contact_email, f"We got your message ({conversation.reference})", body)


def send_guest_reply(conversation, message):
    body = (
        f"Hi {conversation.contact_name},\n\n{message.body}\n\n"
        f"(Re: {conversation.subject or 'your enquiry'}, ref {conversation.reference}. "
        f"Just reply to this email to continue.)"
        f"{_sign_off()}"
    )
    return send_email(
        conversation.contact_email,
        f"Re: {conversation.subject or 'Your enquiry'} [{conversation.reference}]",
        body,
        reply_to=get_setting("contact_email") or None,
    )


def send_booking_received(booking):
    when = _when(booking)
    body = (
        f"Hi {booking.contact_name},\n\n"
        f"We've received your consultation request for {booking.service.name}.\n\n"
        f"Reference: {booking.reference}\n"
        f"Requested slot: {when}\n"
        f"Status: {booking.status_label}\n\n"
        f"We'll confirm by email once the slot is approved. To check on it later, use your reference "
        f"and this email address at {site_url('/track')}."
        f"{_sign_off()}"
    )
    return send_email(booking.contact_email, f"Booking request received ({booking.reference})", body)


def send_booking_update(booking, headline):
    body = (
        f"Hi {booking.contact_name},\n\n{headline}\n\n"
        f"Reference: {booking.reference}\n"
        f"Service: {booking.service.name}\n"
        f"Slot: {_when(booking)}\n"
        f"Status: {booking.status_label}"
        f"{_sign_off()}"
    )
    return send_email(booking.contact_email, f"Booking {booking.status_label.lower()} ({booking.reference})", body)


def send_password_reset(user, raw_token):
    link = site_url(f"/reset-password/{raw_token}")
    hours = current_app.config["PASSWORD_RESET_HOURS"]
    body = (
        f"Hi {user.first_name},\n\nUse this link to choose a new password:\n{link}\n\n"
        f"It works once and expires in {hours} hour(s). If you didn't ask for this, ignore the email."
        f"{_sign_off()}"
    )
    return send_email(user.email, "Reset your password", body)


def send_verification(user, raw_token, address):
    link = site_url(f"/verify-email/{raw_token}")
    hours = current_app.config["EMAIL_VERIFY_HOURS"]
    body = (
        f"Hi {user.first_name},\n\nPlease confirm this email address:\n{link}\n\n"
        f"The link expires in {hours} hours."
        f"{_sign_off()}"
    )
    return send_email(address, "Confirm your email address", body)


def send_staff_alert(subject, body):
    # goes to the studio's public contact address; blank means nobody to alert
    target = get_setting("contact_email")
    if not target or target == "hello@example.com":
        return "not_configured"
    return send_email(target, subject, body)


def _when(booking):
    appt = booking.appointment
    if not appt:
        return "not set"
    return f"{appt.slot_date.strftime('%A, %d %B %Y')} at {appt.slot_time.strftime('%H:%M')}"
