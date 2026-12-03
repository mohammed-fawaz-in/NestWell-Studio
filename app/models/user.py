import hashlib
import secrets
from datetime import timedelta

from flask_login import UserMixin
from sqlalchemy.orm import validates
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from .base import SoftDeleteMixin, TimestampMixin, iso, utcnow

ROLE_SUPER_ADMIN = "super_admin"
ROLE_ADMIN = "admin"
ROLE_STAFF = "staff"
ROLE_CUSTOMER = "customer"
STAFF_ROLES = (ROLE_SUPER_ADMIN, ROLE_ADMIN, ROLE_STAFF)
ROLE_DESCRIPTIONS = {
    ROLE_SUPER_ADMIN: "Full access including staff and role management",
    ROLE_ADMIN: "Manage content, customers, settings and logs",
    ROLE_STAFF: "Handle bookings and messages",
    ROLE_CUSTOMER: "Registered customer account",
}

user_roles = db.Table(
    "user_roles",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)

# A dummy hash so failed lookups cost the same as real ones (reduces user enumeration by timing).
DUMMY_HASH = generate_password_hash("not-a-real-password")


class Role(db.Model):
    __tablename__ = "roles"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False)
    description = db.Column(db.String(200))


class User(UserMixin, TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(32))
    bio = db.Column(db.String(500))
    password_hash = db.Column(db.String(255), nullable=False)
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    last_login_at = db.Column(db.DateTime)
    failed_login_attempts = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)

    roles = db.relationship(
        "Role", secondary=user_roles, lazy="selectin", backref=db.backref("users", lazy="dynamic")
    )

    @validates("email")
    def _normalise_email(self, _key, value):
        return (value or "").strip().lower()

    # --- authentication -------------------------------------------------
    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):  # Flask-Login hook
        return bool(self.is_active_account) and self.deleted_at is None

    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > utcnow())

    def register_failed_login(self, max_attempts=5, lockout_minutes=15):
        self.failed_login_attempts = (self.failed_login_attempts or 0) + 1
        if self.failed_login_attempts >= max_attempts:
            self.locked_until = utcnow() + timedelta(minutes=lockout_minutes)
            self.failed_login_attempts = 0

    def reset_login_failures(self):
        self.failed_login_attempts = 0
        self.locked_until = None

    # --- roles ----------------------------------------------------------
    @property
    def role_names(self):
        return [r.name for r in self.roles]

    def has_role(self, *names) -> bool:
        return any(r.name in names for r in self.roles)

    @property
    def is_staff_member(self) -> bool:
        return self.has_role(*STAFF_ROLES)

    @property
    def is_customer(self) -> bool:
        return self.has_role(ROLE_CUSTOMER) and not self.is_staff_member

    @property
    def primary_role(self) -> str:
        for name in STAFF_ROLES:
            if self.has_role(name):
                return name
        return ROLE_CUSTOMER

    @property
    def first_name(self) -> str:
        return (self.full_name or "").split(" ")[0]

    def to_dict(self, include_private=True):
        data = {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "bio": self.bio,
            "email_verified": self.email_verified,
            "role": self.primary_role,
            "is_active": self.is_active_account,
            "created_at": iso(self.created_at),
            "last_login_at": iso(self.last_login_at),
        }
        if not include_private:
            data.pop("last_login_at")
        return data  # never includes password_hash or tokens


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class _TokenOps:
    """Shared behaviour. Only a SHA-256 hash of each token is stored; the raw value goes in the email."""

    @classmethod
    def issue(cls, user, hours: int, **extra) -> str:
        # old unused tokens die when a new one is issued
        cls.query.filter_by(user_id=user.id, used_at=None).update({"used_at": utcnow()})
        raw = secrets.token_urlsafe(32)
        db.session.add(
            cls(user_id=user.id, token_hash=hash_token(raw),
                expires_at=utcnow() + timedelta(hours=hours), **extra)
        )
        return raw

    @classmethod
    def lookup(cls, raw: str):
        if not raw:
            return None
        token = cls.query.filter_by(token_hash=hash_token(raw)).first()
        if token and token.used_at is None and token.expires_at > utcnow():
            return token
        return None


class PasswordResetToken(_TokenOps, db.Model):
    __tablename__ = "password_reset_tokens"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    user = db.relationship("User")


class EmailVerificationToken(_TokenOps, db.Model):
    __tablename__ = "email_verification_tokens"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    email = db.Column(db.String(255), nullable=False)  # the address being verified (differs on email change)
    token_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    user = db.relationship("User")
