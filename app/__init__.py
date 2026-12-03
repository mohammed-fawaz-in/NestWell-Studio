import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, redirect, render_template, request, url_for
from flask_login import current_user
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from config import config_by_name

from .extensions import csrf, db, login_manager, mail, migrate
from .utils.http import fail
from .utils.text import indian_group

CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://unpkg.com",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob:",
    "frame-src https://www.google.com",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self'",
])


def create_app(config_name=None):
    config_name = config_name or os.environ.get("APP_ENV", "development")
    cfg = config_by_name[config_name]

    app = Flask(__name__)
    app.config.from_object(cfg)
    cfg.init_app(app)

    if app.config.get("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    _setup_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    mail.init_app(app)

    login_manager.session_protection = "strong"
    login_manager.login_view = "auth.login"

    from .models import User  # noqa: F401  (models must be imported so metadata knows them)

    @login_manager.user_loader
    def load_user(user_id):
        user = db.session.get(User, int(user_id))
        return user if user and user.is_active else None

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return fail("Please sign in to continue.", 401)
        target = "admin.login" if request.path.startswith("/admin") else "auth.login"
        return redirect(url_for(target, next=request.path))

    _register_blueprints(app)
    _register_template_helpers(app)
    _register_errors(app)
    _register_hooks(app)

    from .cli import register_cli
    register_cli(app)
    return app


def _register_blueprints(app):
    from .routes.admin import bp as admin_bp
    from .routes.admin_content import bp as admin_content_bp
    from .routes.auth import bp as auth_bp
    from .routes.bookings import bp as bookings_bp
    from .routes.customer import bp as customer_bp
    from .routes.messages import bp as messages_bp
    from .routes.public import bp as public_bp

    for blueprint in (public_bp, auth_bp, bookings_bp, messages_bp, customer_bp, admin_bp, admin_content_bp):
        app.register_blueprint(blueprint)


def _register_template_helpers(app):
    from .models import DEFAULT_SETTINGS, Notification, get_settings

    @app.template_filter("upload")
    def upload_url(name):
        if not name:
            return url_for("static", filename="images/placeholder.svg")
        return url_for("static", filename=f"uploads/{name}")

    @app.template_filter("money")
    def money(value, symbol=None):
        if value in (None, ""):
            return "-"
        return f"{symbol or get_settings().get('currency_symbol', '₹')}{indian_group(value)}"

    @app.template_filter("nice_date")
    def nice_date(value, fmt="%d %b %Y"):
        return value.strftime(fmt) if value else ""

    @app.context_processor
    def inject_globals():
        try:
            site = get_settings()
            unread = 0
            if current_user.is_authenticated:
                unread = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        except Exception:  # db not ready or broken, still render the error page
            site, unread = dict(DEFAULT_SETTINGS), 0
        return {"site": site, "unread_notifications": unread, "year": datetime.utcnow().year}


def _register_errors(app):
    messages = {
        400: "That request didn't look right.",
        403: "You don't have access to this page.",
        404: "We couldn't find that page.",
        405: "That action isn't allowed here.",
        413: "That upload is too large.",
        429: "Too many requests. Please slow down.",
    }

    def respond(code, message):
        if request.path.startswith("/api/"):
            return fail(message, code)
        return render_template("errors/error.html", code=code, message=message), code

    @app.errorhandler(HTTPException)
    def handle_http(err):
        code = err.code or 500
        message = messages.get(code, err.description)
        if err.__class__.__name__ == "CSRFError":
            message = "Your session expired. Please refresh the page and try again."
        return respond(code, message)

    @app.errorhandler(500)
    def handle_500(err):
        db.session.rollback()
        app.logger.exception("unhandled error on %s", request.path)
        return respond(500, "Something went wrong on our side. Please try again in a moment.")


def _register_hooks(app):
    @app.after_request
    def headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not app.debug and app.config.get("SESSION_COOKIE_SECURE"):
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        path = request.path
        if path.startswith(("/api/", "/admin", "/account")):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.teardown_request
    def cleanup(exc):
        if exc:
            db.session.rollback()


def _setup_logging(app):
    if app.config.get("TESTING"):
        return
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    app.logger.setLevel(logging.DEBUG if app.debug else logging.INFO)
    if not app.debug:
        log_dir = Path(app.root_path).parent / "logs"
        log_dir.mkdir(exist_ok=True)
        handler = RotatingFileHandler(log_dir / "app.log", maxBytes=1_000_000, backupCount=5)
        handler.setFormatter(fmt)
        app.logger.addHandler(handler)
    logging.getLogger("app").setLevel(logging.INFO)
