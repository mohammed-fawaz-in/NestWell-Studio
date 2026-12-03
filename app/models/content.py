from flask import g, has_request_context

from ..extensions import db
from .base import TimestampMixin, utcnow


class Testimonial(TimestampMixin, db.Model):
    __tablename__ = "testimonials"
    __table_args__ = (db.CheckConstraint("rating between 1 and 5", name="ck_testimonial_rating"),)

    id = db.Column(db.Integer, primary_key=True)
    author_name = db.Column(db.String(120), nullable=False)
    author_title = db.Column(db.String(160))
    content = db.Column(db.Text, nullable=False)
    rating = db.Column(db.Integer, nullable=False, default=5)
    is_published = db.Column(db.Boolean, nullable=False, default=True, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    def to_dict(self):
        return {
            "id": self.id, "author_name": self.author_name, "author_title": self.author_title,
            "content": self.content, "rating": self.rating, "is_published": self.is_published,
            "sort_order": self.sort_order,
        }


class FAQ(db.Model):
    __tablename__ = "faqs"
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.String(300), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_published = db.Column(db.Boolean, nullable=False, default=True)

    def to_dict(self):
        return {
            "id": self.id, "question": self.question, "answer": self.answer,
            "sort_order": self.sort_order, "is_published": self.is_published,
        }


class TeamMember(db.Model):
    __tablename__ = "team_members"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    role_title = db.Column(db.String(120))
    bio = db.Column(db.String(600))
    photo = db.Column(db.String(255))
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_published = db.Column(db.Boolean, nullable=False, default=True)

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "role_title": self.role_title, "bio": self.bio,
            "photo": self.photo, "sort_order": self.sort_order, "is_published": self.is_published,
        }


class PricingRule(db.Model):
    """Admin-editable inputs for the budget estimator."""

    __tablename__ = "pricing_rules"
    __table_args__ = (db.UniqueConstraint("group", "key", name="uq_pricing_group_key"),)

    id = db.Column(db.Integer, primary_key=True)
    group = db.Column(db.String(30), nullable=False, index=True)  # rate | quality | design | kitchen | bedroom
    key = db.Column(db.String(40), nullable=False)
    label = db.Column(db.String(80), nullable=False)
    value = db.Column(db.Numeric(12, 2), nullable=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    def to_dict(self):
        return {
            "id": self.id, "group": self.group, "key": self.key, "label": self.label,
            "value": float(self.value), "sort_order": self.sort_order, "is_active": self.is_active,
        }


class Setting(db.Model):
    __tablename__ = "settings"
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)


DEFAULT_SETTINGS = {
    "studio_name": "Studio Meridian",
    "tagline": "Interior architecture & design",
    "logo": "",
    "contact_email": "hello@example.com",
    "contact_phone": "+91 00000 00000",
    "whatsapp_number": "",
    "address": "Add your studio address in Admin → Settings",
    "working_hours": "Mon–Sat, 10:00 – 18:00",
    "map_embed_url": "",
    "instagram_url": "",
    "facebook_url": "",
    "pinterest_url": "",
    "linkedin_url": "",
    "hero_headline": "Spaces designed to be lived in, beautifully.",
    "hero_subtext": "We are an interior design studio creating calm, considered homes and workplaces — from first sketch to final styling.",
    "philosophy_text": "Good design is quiet. We edit, refine and then edit again, until every material, proportion and light source has a reason to be there.",
    "about_story": "Founded on the belief that interiors shape how we feel, our studio blends architectural thinking with warm, tactile materials.",
    "mission": "To make thoughtfully designed spaces accessible, transparent and a pleasure to commission.",
    "vision": "A world where every home and workplace supports the way people actually live.",
    "stat_years": "10",
    "stat_projects": "150",
    "stat_clients": "120",
    "stat_awards": "8",
    "footer_text": "Interior architecture & design studio.",
    "currency_symbol": "₹",
    "studio_timezone": "Asia/Kolkata",
    "booking_slot_times": "10:00,11:30,14:00,15:30,17:00",
    "booking_days_ahead": "60",
    "booking_min_notice_days": "1",
    "booking_closed_weekdays": "6",  # 0 = Monday … 6 = Sunday
}


def get_settings() -> dict:
    """All settings merged over defaults. Cached for the duration of a request."""
    if has_request_context() and hasattr(g, "_settings_cache"):
        return g._settings_cache
    data = dict(DEFAULT_SETTINGS)
    for row in Setting.query.all():
        if row.value is not None:
            data[row.key] = row.value
    if has_request_context():
        g._settings_cache = data
    return data


def get_setting(key: str, default=None):
    return get_settings().get(key, default)


def invalidate_settings_cache():
    if has_request_context() and hasattr(g, "_settings_cache"):
        del g._settings_cache
