from decimal import Decimal, InvalidOperation

from flask import Blueprint, request
from flask_login import current_user
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import (
    FAQ, Category, InspirationItem, PricingRule, Project, ProjectImage, ProjectMaterial, Service, TeamMember,
    Testimonial,
)
from ..services.notification_service import log_activity
from ..services.upload_service import UploadError, delete_image, save_image
from ..utils.http import fail, ok, paged, payload
from ..utils.security import admin_api
from ..utils.text import unique_slug
from ..utils.validation import Fields
from .public import like_pattern

bp = Blueprint("admin_content", __name__)


def _me():
    return current_user._get_current_object()


def _flag(value):
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


# ---- portfolio ----------------------------------------------------------------

def _project_fields(partial=False):
    form = request.form
    f = Fields(form.to_dict())
    if not partial or "title" in form:
        f.text("title", "Title", required=True, max_len=160, min_len=2)
    for name, label, limit in (("summary", "Summary", 300), ("description", "Description", 8000), ("location", "Location", 160)):
        if not partial or name in form:
            f.text(name, label, max_len=limit)
    if not partial or "property_size_sqft" in form:
        f.integer("property_size_sqft", "Property size", minimum=1, maximum=10_000_000)
    if not partial or "completed_on" in form:
        f.date("completed_on", "Completion date", required=False)
    return f


def _int_list(values):
    return [int(v) for v in values if str(v).strip().isdigit()]


def _apply_project(project, f, partial):
    form = request.form
    for key, value in f.clean.items():
        setattr(project, key, value)
    for flag in ("is_featured", "is_published"):
        if flag in form:
            setattr(project, flag, _flag(form[flag]))
    if "category_ids" in form:
        ids = _int_list(form.getlist("category_ids"))
        project.categories = Category.query.filter(Category.id.in_(ids)).all() if ids else []
    if "materials" in form:
        names = [m.strip()[:120] for m in form["materials"].replace(",", "\n").splitlines() if m.strip()][:30]
        project.materials = [ProjectMaterial(name=n) for n in names]


def _store_images(project, fresh):
    """Saves uploads. `fresh` collects filenames so a failure half way can clean up after itself."""
    alt = project.title
    order = max([i.sort_order for i in project.images] or [0])
    for upload in request.files.getlist("gallery"):
        if upload and upload.filename:
            name = save_image(upload)
            fresh.append(name)
            order += 1
            project.images.append(ProjectImage(filename=name, kind="gallery", alt_text=alt, sort_order=order))
    for kind in ("before", "after"):
        upload = request.files.get(kind)
        if upload and upload.filename:
            name = save_image(upload)
            fresh.append(name)
            for old in [i for i in project.images if i.kind == kind]:
                project.images.remove(old)
                delete_image(old.filename)
            project.images.append(ProjectImage(filename=name, kind=kind, alt_text=f"{alt} ({kind})"))


@bp.get("/api/admin/projects")
@admin_api
def api_projects():
    query = Project.query.filter(Project.deleted_at.is_(None))
    q = request.args.get("q", "").strip()[:80]
    if q:
        pat = like_pattern(q)
        query = query.filter(or_(Project.title.ilike(pat, escape="\\"), Project.location.ilike(pat, escape="\\")))
    state = request.args.get("state")
    if state == "published":
        query = query.filter(Project.is_published.is_(True))
    elif state == "draft":
        query = query.filter(Project.is_published.is_(False))
    return ok(paged(query.order_by(Project.created_at.desc()), lambda p: p.to_dict(), default=30))


@bp.get("/api/admin/projects/<int:project_id>")
@admin_api
def api_project(project_id):
    project = Project.query.filter_by(id=project_id, deleted_at=None).first()
    if not project:
        return fail("Project not found.", 404)
    return ok(project.to_dict(detail=True))


@bp.post("/api/admin/projects")
@admin_api
def api_project_create():
    f = _project_fields()
    if not f.ok:
        return fail("Please fix the highlighted fields.", 422, f.errors)
    project = Project(slug=unique_slug(Project, f.clean["title"]), title=f.clean["title"])
    fresh = []
    try:
        _apply_project(project, f, partial=False)
        db.session.add(project)
        _store_images(project, fresh)
        db.session.flush()
        log_activity("project_created", "project", project.id, project.title, _me())
        db.session.commit()
    except UploadError as err:
        db.session.rollback()
        for name in fresh:
            delete_image(name)
        return fail(str(err), 422, {"images": str(err)})
    return ok(project.to_dict(detail=True), "Project created.", 201)


@bp.put("/api/admin/projects/<int:project_id>")
@admin_api
def api_project_update(project_id):
    project = Project.query.filter_by(id=project_id, deleted_at=None).first()
    if not project:
        return fail("Project not found.", 404)
    f = _project_fields(partial=True)
    if not f.ok:
        return fail("Please fix the highlighted fields.", 422, f.errors)
    fresh, to_delete = [], []
    try:
        _apply_project(project, f, partial=True)
        remove = set(_int_list(request.form.getlist("remove_image_ids")))
        for image in list(project.images):
            if image.id in remove:
                project.images.remove(image)
                to_delete.append(image.filename)
        _store_images(project, fresh)
        log_activity("project_updated", "project", project.id, project.title, _me())
        db.session.commit()
    except UploadError as err:
        db.session.rollback()
        for name in fresh:
            delete_image(name)
        return fail(str(err), 422, {"images": str(err)})
    for name in to_delete:  # only after the commit worked
        delete_image(name)
    return ok(project.to_dict(detail=True), "Project saved.")


@bp.delete("/api/admin/projects/<int:project_id>")
@admin_api
def api_project_delete(project_id):
    project = Project.query.filter_by(id=project_id, deleted_at=None).first()
    if not project:
        return fail("Project not found.", 404)
    project.soft_delete()
    project.is_published = False
    log_activity("project_deleted", "project", project.id, project.title, _me())
    db.session.commit()
    return ok(message="Project deleted.")


# ---- simple resources ----------------------------------------------------------
# services, testimonials, faqs, team, categories, inspiration and pricing all follow the same
# shape, so they share one set of handlers instead of seven copies of the same code.

def _decimal(value):
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return number if number >= 0 else None


RESOURCES = {
    "services": {
        "model": Service, "label": "Service", "image_field": "image", "slug_from": "name", "soft": True,
        "order": (Service.sort_order, Service.id),
        "fields": {
            "name": ("text", {"required": True, "max_len": 120, "min_len": 2}),
            "short_description": ("text", {"max_len": 300}),
            "description": ("text", {"max_len": 4000}),
            "sort_order": ("int", {"minimum": 0, "maximum": 9999}),
            "is_active": ("bool", {}),
        },
    },
    "testimonials": {
        "model": Testimonial, "label": "Testimonial",
        "order": (Testimonial.sort_order, Testimonial.id.desc()),
        "fields": {
            "author_name": ("text", {"required": True, "max_len": 120}),
            "author_title": ("text", {"max_len": 160}),
            "content": ("text", {"required": True, "max_len": 1500, "min_len": 10}),
            "rating": ("int", {"minimum": 1, "maximum": 5}),
            "sort_order": ("int", {"minimum": 0, "maximum": 9999}),
            "is_published": ("bool", {}),
        },
    },
    "faqs": {
        "model": FAQ, "label": "FAQ", "order": (FAQ.sort_order, FAQ.id),
        "fields": {
            "question": ("text", {"required": True, "max_len": 300}),
            "answer": ("text", {"required": True, "max_len": 3000}),
            "sort_order": ("int", {"minimum": 0, "maximum": 9999}),
            "is_published": ("bool", {}),
        },
    },
    "team": {
        "model": TeamMember, "label": "Team member", "image_field": "photo",
        "order": (TeamMember.sort_order, TeamMember.id),
        "fields": {
            "name": ("text", {"required": True, "max_len": 120}),
            "role_title": ("text", {"max_len": 120}),
            "bio": ("text", {"max_len": 600}),
            "sort_order": ("int", {"minimum": 0, "maximum": 9999}),
            "is_published": ("bool", {}),
        },
    },
    "categories": {
        "model": Category, "label": "Category", "slug_from": "name", "order": (Category.sort_order, Category.name),
        "fields": {
            "name": ("text", {"required": True, "max_len": 80}),
            "sort_order": ("int", {"minimum": 0, "maximum": 9999}),
        },
    },
    "inspiration": {
        "model": InspirationItem, "label": "Inspiration image", "image_field": "image", "image_required": True,
        "order": (InspirationItem.id.desc(),),
        "fields": {
            "title": ("text", {"required": True, "max_len": 160}),
            "room": ("text", {"max_len": 60}),
            "style": ("text", {"max_len": 60}),
            "color": ("text", {"max_len": 40}),
            "category_id": ("int", {"minimum": 1}),
            "is_published": ("bool", {}),
        },
    },
    "pricing": {
        "model": PricingRule, "label": "Pricing rule", "order": (PricingRule.group, PricingRule.sort_order, PricingRule.id),
        "fields": {
            "group": ("choice", {"options": ("rate", "quality", "design", "kitchen", "extra")}),
            "key": ("text", {"required": True, "max_len": 40}),
            "label": ("text", {"required": True, "max_len": 80}),
            "value": ("decimal", {}),
            "sort_order": ("int", {"minimum": 0, "maximum": 9999}),
            "is_active": ("bool", {}),
        },
    },
}


def _collect(spec, data, partial):
    f = Fields(data)
    for name, (kind, opts) in spec.items():
        if partial and name not in data:
            continue
        if kind == "text":
            f.text(name, **opts)
        elif kind == "int":
            f.integer(name, **opts)
        elif kind == "bool":
            f.boolean(name, default=True)  # new rows start visible unless the form says otherwise
        elif kind == "choice":
            f.choice(name, opts["options"], required=True)
        elif kind == "decimal":
            number = _decimal(data.get(name))
            if number is None:
                f.error(name, "Enter a positive number.")
            f._store(name, number)
    return f


def _register(name, cfg):
    model, label = cfg["model"], cfg["label"]
    image_field = cfg.get("image_field")
    spec = cfg["fields"]

    def query():
        q = model.query
        if cfg.get("soft"):
            q = q.filter(model.deleted_at.is_(None))
        return q

    def list_view():
        return ok([row.to_dict() for row in query().order_by(*cfg["order"]).all()])

    def save(row, f, creating):
        for key, value in f.clean.items():
            if value is None and key in ("sort_order", "rating"):
                continue  # blank number box, keep the column default
            setattr(row, key, value)
        if "pricing" == name and f.clean.get("key"):
            row.key = f.clean["key"].lower().replace(" ", "_")
        if creating and cfg.get("slug_from"):
            row.slug = unique_slug(model, f.clean[cfg["slug_from"]])

    def create_view():
        data = payload()
        f = _collect(spec, data, partial=False)
        upload = request.files.get(image_field) if image_field else None
        if cfg.get("image_required") and not (upload and upload.filename):
            f.error("image", "Please choose an image.")
        if not f.ok:
            return fail("Please fix the highlighted fields.", 422, f.errors)
        row, new_name = model(), None
        try:
            save(row, f, True)
            if upload and upload.filename:
                new_name = save_image(upload)
                setattr(row, image_field, new_name)
            db.session.add(row)
            db.session.flush()
            log_activity(f"{name}_created", name, row.id, _label(row), _me())
            db.session.commit()
        except UploadError as err:
            db.session.rollback()
            return fail(str(err), 422, {"image": str(err)})
        except IntegrityError:
            db.session.rollback()
            delete_image(new_name)
            return fail("That already exists.", 409)
        return ok(row.to_dict(), f"{label} added.", 201)

    def update_view(item_id):
        row = query().filter(model.id == item_id).first()
        if not row:
            return fail(f"{label} not found.", 404)
        data = payload()
        f = _collect(spec, data, partial=True)
        if not f.ok:
            return fail("Please fix the highlighted fields.", 422, f.errors)
        upload = request.files.get(image_field) if image_field else None
        old_image, new_name = (getattr(row, image_field) if image_field else None), None
        try:
            save(row, f, False)
            if upload and upload.filename:
                new_name = save_image(upload)
                setattr(row, image_field, new_name)
            log_activity(f"{name}_updated", name, row.id, _label(row), _me())
            db.session.commit()
        except UploadError as err:
            db.session.rollback()
            return fail(str(err), 422, {"image": str(err)})
        except IntegrityError:
            db.session.rollback()
            delete_image(new_name)
            return fail("That already exists.", 409)
        if new_name:
            delete_image(old_image)
        return ok(row.to_dict(), f"{label} saved.")

    def delete_view(item_id):
        row = query().filter(model.id == item_id).first()
        if not row:
            return fail(f"{label} not found.", 404)
        log_activity(f"{name}_deleted", name, row.id, _label(row), _me())
        if cfg.get("soft"):
            row.soft_delete()
            row.is_active = False
        else:
            image = getattr(row, image_field) if image_field else None
            db.session.delete(row)
            db.session.flush()
            delete_image(image)
        db.session.commit()
        return ok(message=f"{label} deleted.")

    base = f"/api/admin/{name}"
    bp.add_url_rule(base, f"{name}_list", admin_api(list_view), methods=["GET"])
    bp.add_url_rule(base, f"{name}_create", admin_api(create_view), methods=["POST"])
    bp.add_url_rule(f"{base}/<int:item_id>", f"{name}_update", admin_api(update_view), methods=["PUT"])
    bp.add_url_rule(f"{base}/<int:item_id>", f"{name}_delete", admin_api(delete_view), methods=["DELETE"])


def _label(row):
    for attr in ("name", "title", "author_name", "question", "label"):
        if getattr(row, attr, None):
            return str(getattr(row, attr))[:120]
    return str(row.id)


for _name, _cfg in RESOURCES.items():
    _register(_name, _cfg)
