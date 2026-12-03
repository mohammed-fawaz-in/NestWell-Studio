from ..extensions import db
from .base import TimestampMixin, iso, utcnow

BOOKING_STATUSES = ("pending", "confirmed", "in_progress", "completed", "cancelled", "rejected")
STATUS_LABELS = {
    "pending": "Pending",
    "confirmed": "Confirmed",
    "in_progress": "In Progress",
    "completed": "Completed",
    "cancelled": "Cancelled",
    "rejected": "Rejected",
}
PROPERTY_TYPES = ("apartment", "villa", "independent_house", "office", "retail", "other")
PROPERTY_LABELS = {
    "apartment": "Apartment", "villa": "Villa", "independent_house": "Independent house",
    "office": "Office", "retail": "Retail / hospitality", "other": "Other",
}


class Booking(TimestampMixin, db.Model):
    __tablename__ = "bookings"
    __table_args__ = (
        db.CheckConstraint(
            "status in ('pending','confirmed','in_progress','completed','cancelled','rejected')",
            name="ck_booking_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), nullable=False, unique=True, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    contact_name = db.Column(db.String(120), nullable=False)
    contact_email = db.Column(db.String(255), nullable=False, index=True)
    contact_phone = db.Column(db.String(32), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey("services.id", ondelete="RESTRICT"), nullable=False, index=True)
    property_type = db.Column(db.String(30), nullable=False)
    property_location = db.Column(db.String(200), nullable=False)
    property_size_sqft = db.Column(db.Integer)
    estimated_budget = db.Column(db.Integer)  # whole currency units
    description = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    assigned_staff_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    internal_notes = db.Column(db.Text)

    user = db.relationship("User", foreign_keys=[user_id], backref=db.backref("bookings", lazy="dynamic"))
    assigned_staff = db.relationship("User", foreign_keys=[assigned_staff_id])
    service = db.relationship("Service")
    appointment = db.relationship(
        "Appointment", backref="booking", uselist=False, cascade="all, delete-orphan", lazy="joined"
    )
    history = db.relationship(
        "BookingStatusHistory", backref="booking", cascade="all, delete-orphan",
        order_by="BookingStatusHistory.created_at, BookingStatusHistory.id",
    )
    change_requests = db.relationship(
        "BookingChangeRequest", backref="booking", cascade="all, delete-orphan",
        order_by="BookingChangeRequest.created_at.desc()",
    )

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status)

    def to_dict(self, admin=False):
        appt = self.appointment
        data = {
            "id": self.id,
            "reference": self.reference,
            "status": self.status,
            "status_label": self.status_label,
            "service": {"id": self.service.id, "name": self.service.name} if self.service else None,
            "property_type": self.property_type,
            "property_type_label": PROPERTY_LABELS.get(self.property_type, self.property_type),
            "property_location": self.property_location,
            "property_size_sqft": self.property_size_sqft,
            "estimated_budget": self.estimated_budget,
            "description": self.description,
            "appointment_date": appt.slot_date.isoformat() if appt else None,
            "appointment_time": appt.slot_time.strftime("%H:%M") if appt else None,
            "created_at": iso(self.created_at),
            "contact_name": self.contact_name,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
        }
        if admin:
            data.update(
                user_id=self.user_id,
                is_guest=self.user_id is None,
                assigned_staff_id=self.assigned_staff_id,
                assigned_staff=self.assigned_staff.full_name if self.assigned_staff else None,
                internal_notes=self.internal_notes,
            )
        return data


class Appointment(db.Model):
    """The calendar slot held by a booking. A partial unique index guarantees one *active* booking per slot."""

    __tablename__ = "appointments"
    __table_args__ = (
        db.Index(
            "uq_appointments_active_slot", "slot_date", "slot_time", unique=True,
            sqlite_where=db.text("is_active = 1"),
            postgresql_where=db.text("is_active = true"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, unique=True)
    slot_date = db.Column(db.Date, nullable=False, index=True)
    slot_time = db.Column(db.Time, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class BookingStatusHistory(db.Model):
    __tablename__ = "booking_status_history"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status = db.Column(db.String(20))
    to_status = db.Column(db.String(20), nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    note = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    changed_by = db.relationship("User")

    def to_dict(self):
        return {
            "from_status": self.from_status, "to_status": self.to_status,
            "to_label": STATUS_LABELS.get(self.to_status, self.to_status),
            "note": self.note, "created_at": iso(self.created_at),
            "changed_by": self.changed_by.full_name if self.changed_by else None,
        }


class BookingChangeRequest(db.Model):
    """A customer asking to cancel or reschedule. Staff resolve it by acting on the booking."""

    __tablename__ = "booking_change_requests"
    __table_args__ = (
        db.CheckConstraint("kind in ('cancel','reschedule')", name="ck_change_kind"),
        db.CheckConstraint("status in ('open','resolved','declined')", name="ck_change_status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    kind = db.Column(db.String(12), nullable=False)
    preferred_date = db.Column(db.Date)
    preferred_time = db.Column(db.Time)
    message = db.Column(db.String(1000))
    status = db.Column(db.String(10), nullable=False, default="open")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    resolved_at = db.Column(db.DateTime)

    def to_dict(self):
        return {
            "id": self.id, "kind": self.kind, "status": self.status, "message": self.message,
            "preferred_date": self.preferred_date.isoformat() if self.preferred_date else None,
            "preferred_time": self.preferred_time.strftime("%H:%M") if self.preferred_time else None,
            "created_at": iso(self.created_at),
        }
