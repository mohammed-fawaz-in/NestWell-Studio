from ..extensions import db
from .base import SoftDeleteMixin, TimestampMixin, iso, utcnow

project_categories = db.Table(
    "project_categories",
    db.Column("project_id", db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
    db.Column("category_id", db.Integer, db.ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True),
)


class Category(db.Model):
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    slug = db.Column(db.String(100), nullable=False, unique=True, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "slug": self.slug, "sort_order": self.sort_order}


class Project(TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(180), nullable=False, unique=True, index=True)
    summary = db.Column(db.String(300))
    description = db.Column(db.Text)
    location = db.Column(db.String(160))
    property_size_sqft = db.Column(db.Integer)
    completed_on = db.Column(db.Date)
    is_featured = db.Column(db.Boolean, nullable=False, default=False, index=True)
    is_published = db.Column(db.Boolean, nullable=False, default=False, index=True)

    categories = db.relationship(
        "Category", secondary=project_categories, lazy="selectin",
        backref=db.backref("projects", lazy="dynamic"),
    )
    images = db.relationship(
        "ProjectImage", backref="project", cascade="all, delete-orphan",
        order_by="ProjectImage.sort_order, ProjectImage.id", lazy="selectin",
    )
    materials = db.relationship(
        "ProjectMaterial", backref="project", cascade="all, delete-orphan",
        order_by="ProjectMaterial.id", lazy="selectin",
    )

    @property
    def gallery_images(self):
        return [i for i in self.images if i.kind == "gallery"]

    @property
    def before_image(self):
        return next((i for i in self.images if i.kind == "before"), None)

    @property
    def after_image(self):
        return next((i for i in self.images if i.kind == "after"), None)

    @property
    def cover(self):
        gallery = self.gallery_images
        return gallery[0].filename if gallery else (self.after_image.filename if self.after_image else None)

    def to_dict(self, detail=False, saved_ids=None):
        data = {
            "id": self.id,
            "title": self.title,
            "slug": self.slug,
            "summary": self.summary,
            "location": self.location,
            "property_size_sqft": self.property_size_sqft,
            "completed_on": self.completed_on.isoformat() if self.completed_on else None,
            "is_featured": self.is_featured,
            "is_published": self.is_published,
            "cover": self.cover,
            "categories": [c.to_dict() for c in self.categories],
        }
        if saved_ids is not None:
            data["is_saved"] = self.id in saved_ids
        if detail:
            data.update(
                description=self.description,
                materials=[m.name for m in self.materials],
                images=[i.to_dict() for i in self.images],
                before=self.before_image.filename if self.before_image else None,
                after=self.after_image.filename if self.after_image else None,
            )
        return data


class ProjectImage(db.Model):
    __tablename__ = "project_images"
    __table_args__ = (db.CheckConstraint("kind in ('gallery','before','after')", name="ck_project_image_kind"),)

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(10), nullable=False, default="gallery")
    alt_text = db.Column(db.String(200))
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    def to_dict(self):
        return {"id": self.id, "filename": self.filename, "kind": self.kind, "alt_text": self.alt_text}


class ProjectMaterial(db.Model):
    __tablename__ = "project_materials"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)


class SavedProject(db.Model):
    __tablename__ = "saved_projects"
    __table_args__ = (db.UniqueConstraint("user_id", "project_id", name="uq_saved_project"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    project = db.relationship("Project")


class InspirationItem(db.Model):
    __tablename__ = "inspiration_items"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    image = db.Column(db.String(255), nullable=False)
    room = db.Column(db.String(60), index=True)
    style = db.Column(db.String(60), index=True)
    color = db.Column(db.String(40), index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), index=True)
    is_published = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    category = db.relationship("Category")

    def to_dict(self):
        return {
            "id": self.id, "title": self.title, "image": self.image, "room": self.room,
            "style": self.style, "color": self.color, "is_published": self.is_published,
            "category_id": self.category_id,
            "category": self.category.name if self.category else None,
            "created_at": iso(self.created_at),
        }
