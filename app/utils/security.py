import time
from collections import defaultdict, deque
from functools import wraps
from threading import Lock
from urllib.parse import urlparse

from flask import abort, current_app, redirect, request, url_for
from flask_login import current_user

from ..models import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_STAFF, ROLE_SUPER_ADMIN
from .http import fail

STAFF = (ROLE_STAFF, ROLE_ADMIN, ROLE_SUPER_ADMIN)
ADMINS = (ROLE_ADMIN, ROLE_SUPER_ADMIN)
SUPER = (ROLE_SUPER_ADMIN,)

# in-memory limiter. fine for one gunicorn worker; with several workers each one counts
# on its own, so swap this for redis (or flask-limiter) if traffic grows
_hits = defaultdict(deque)
_lock = Lock()


def reset_rate_limits():
    with _lock:
        _hits.clear()


def client_ip():
    return request.remote_addr or "unknown"


def _parse_rule(rule):
    count, per = rule.split("/")
    seconds = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}[per]
    return int(count), seconds


def rate_limit(rule, scope=None):
    count, window = _parse_rule(rule)

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if current_app.config.get("RATELIMIT_ENABLED", True):
                key = (scope or fn.__qualname__, client_ip())
                now = time.monotonic()
                with _lock:
                    hits = _hits[key]
                    while hits and now - hits[0] > window:
                        hits.popleft()
                    if len(hits) >= count:
                        wait = int(window - (now - hits[0])) + 1
                        return fail("Too many attempts. Please wait a bit and try again.", 429, retry_after=wait)
                    hits.append(now)
                    if len(_hits) > 5000:  # don't let the dict grow forever
                        for k in [k for k, v in _hits.items() if not v]:
                            del _hits[k]
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_roles(*roles, api=True, login_endpoint="auth.login"):
    """Gate a view. api=True answers with JSON errors, otherwise redirects/aborts."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                if api:
                    return fail("Please sign in to continue.", 401)
                return redirect(url_for(login_endpoint, next=request.path))
            if roles and not current_user.has_role(*roles):
                if api:
                    return fail("You don't have permission to do that.", 403)
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def staff_api(fn):
    return require_roles(*STAFF)(fn)


def admin_api(fn):
    return require_roles(*ADMINS)(fn)


def super_api(fn):
    return require_roles(*SUPER)(fn)


def customer_api(fn):
    return require_roles(ROLE_CUSTOMER)(fn)


def staff_page(fn):
    return require_roles(*STAFF, api=False, login_endpoint="admin.login")(fn)


def admin_page(fn):
    return require_roles(*ADMINS, api=False, login_endpoint="admin.login")(fn)


def super_page(fn):
    return require_roles(*SUPER, api=False, login_endpoint="admin.login")(fn)


def customer_page(fn):
    return require_roles(ROLE_CUSTOMER, api=False, login_endpoint="auth.login")(fn)


def safe_next(target, fallback):
    # only allow same-site relative paths, otherwise ?next= becomes an open redirect
    if not target:
        return fallback
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//"):
        return fallback
    return target
