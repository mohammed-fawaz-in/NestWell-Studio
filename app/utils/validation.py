import re
from datetime import datetime

try:
    from email_validator import EmailNotValidError, validate_email
except ImportError:  # falls back to a plain regex, install email-validator for the real thing
    validate_email = None

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
PHONE_RE = re.compile(r"^[0-9+\-()\s.]{7,20}$")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def valid_email(value):
    value = (value or "").strip()
    if not value or len(value) > 254:
        return None
    if validate_email:
        try:
            return validate_email(value, check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            return None
    return value.lower() if EMAIL_RE.match(value) else None


def valid_phone(value):
    value = (value or "").strip()
    if not PHONE_RE.match(value):
        return False
    return sum(ch.isdigit() for ch in value) >= 7


def password_problem(password):
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password) > 128:
        return "Password is too long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password needs at least one letter and one number."
    return None


def parse_date(value):
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def parse_time(value):
    try:
        return datetime.strptime(str(value).strip(), "%H:%M").time()
    except (ValueError, TypeError):
        return None


class Fields:
    """Collects cleaned values and per-field errors so routes can return them all at once."""

    def __init__(self, data):
        self.data = data if isinstance(data, dict) else {}
        self.errors = {}
        self.clean = {}

    @property
    def ok(self):
        return not self.errors

    def _raw(self, name):
        value = self.data.get(name)
        if value is None:
            return ""
        return CONTROL_RE.sub("", str(value)).strip()

    def _label(self, name, label):
        return label or name.replace("_", " ").capitalize()

    def error(self, name, message):
        self.errors.setdefault(name, message)

    def _store(self, name, value):
        self.clean[name] = value
        return value

    def text(self, name, label=None, required=False, max_len=255, min_len=0):
        label = self._label(name, label)
        value = self._raw(name)
        if not value:
            if required:
                self.error(name, f"{label} is required.")
            return self._store(name, None)
        if len(value) < min_len:
            self.error(name, f"{label} must be at least {min_len} characters.")
        if len(value) > max_len:
            self.error(name, f"{label} must be {max_len} characters or fewer.")
        return self._store(name, value)

    def email(self, name="email", label="Email", required=True):
        value = self._raw(name)
        if not value:
            if required:
                self.error(name, f"{label} is required.")
            return self._store(name, None)
        cleaned = valid_email(value)
        if not cleaned:
            self.error(name, "Please enter a valid email address.")
        return self._store(name, cleaned)

    def phone(self, name="phone", label="Phone number", required=False):
        value = self._raw(name)
        if not value:
            if required:
                self.error(name, f"{label} is required.")
            return self._store(name, None)
        if not valid_phone(value):
            self.error(name, "Please enter a valid phone number.")
        return self._store(name, value)

    def integer(self, name, label=None, required=False, minimum=None, maximum=None):
        label = self._label(name, label)
        value = self._raw(name)
        if value == "":
            if required:
                self.error(name, f"{label} is required.")
            return self._store(name, None)
        try:
            number = int(float(value))
        except ValueError:
            self.error(name, f"{label} must be a number.")
            return self._store(name, None)
        if minimum is not None and number < minimum:
            self.error(name, f"{label} must be at least {minimum}.")
        if maximum is not None and number > maximum:
            self.error(name, f"{label} must be {maximum} or less.")
        return self._store(name, number)

    def choice(self, name, options, label=None, required=True):
        label = self._label(name, label)
        value = self._raw(name)
        if not value:
            if required:
                self.error(name, f"{label} is required.")
            return self._store(name, None)
        if value not in options:
            self.error(name, f"Please choose a valid {label.lower()}.")
            return self._store(name, None)
        return self._store(name, value)

    def date(self, name, label=None, required=True):
        label = self._label(name, label)
        value = self._raw(name)
        if not value:
            if required:
                self.error(name, f"{label} is required.")
            return self._store(name, None)
        parsed = parse_date(value)
        if not parsed:
            self.error(name, f"{label} must be a valid date.")
        return self._store(name, parsed)

    def time(self, name, label=None, required=True):
        label = self._label(name, label)
        value = self._raw(name)
        if not value:
            if required:
                self.error(name, f"{label} is required.")
            return self._store(name, None)
        parsed = parse_time(value)
        if not parsed:
            self.error(name, f"{label} must be a valid time.")
        return self._store(name, parsed)

    def boolean(self, name, default=False):
        raw = self.data.get(name)
        if raw is None:
            return self._store(name, default)
        if isinstance(raw, bool):
            return self._store(name, raw)
        return self._store(name, str(raw).strip().lower() in {"1", "true", "yes", "on"})
