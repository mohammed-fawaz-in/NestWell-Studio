from flask import Blueprint, Response, abort, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from ..models import (
    FAQ, Category, InspirationItem, Project, SavedProject, Service, TeamMember, Testimonial, get_settings,
)
from ..models.project import project_categories
from ..services import estimator_service
from ..utils.http import fail, ok, page_args, payload
from ..utils.security import rate_limit
from ..utils.validation import Fields

bp = Blueprint("public", __name__)


def like_pattern(text):
    # escape % and _ so a search for "50%" doesn't match everything
    cleaned = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{cleaned}%"


def published_projects():
    return Project.query.filter(Project.is_published.is_(True), Project.deleted_at.is_(None))


def active_services():
    return Service.query.filter_by(is_active=True, deleted_at=None).order_by(Service.sort_order, Service.id)


def saved_ids():
    if current_user.is_authenticated and current_user.is_customer:
        return {row.project_id for row in SavedProject.query.filter_by(user_id=current_user.id)}
    return set()


# ---- pages ------------------------------------------------------------

@bp.get("/")
def home():
    featured = (
        published_projects().filter(Project.is_featured.is_(True))
        .order_by(Project.completed_on.desc().nullslast(), Project.id.desc()).limit(6).all()
    )
    if len(featured) < 3:  # not enough starred ones, top up with the newest
        extra = (
            published_projects().filter(~Project.id.in_([p.id for p in featured] or [0]))
            .order_by(Project.id.desc()).limit(6 - len(featured)).all()
        )
        featured += extra
    ba_project = next((p for p in published_projects().order_by(Project.id.desc()) if p.before_image and p.after_image), None)
    return render_template(
        "public/home.html",
        featured=featured,
        services=active_services().limit(8).all(),
        testimonials=Testimonial.query.filter_by(is_published=True).order_by(Testimonial.sort_order, Testimonial.id.desc()).limit(6).all(),
        ba_project=ba_project,
        saved=saved_ids(),
    )


@bp.get("/about")
def about():
    team = TeamMember.query.filter_by(is_published=True).order_by(TeamMember.sort_order, TeamMember.id).all()
    return render_template("public/about.html", team=team)


@bp.get("/portfolio")
def portfolio():
    return render_template("public/portfolio.html", categories=Category.query.order_by(Category.sort_order, Category.name).all())


@bp.get("/portfolio/<slug>")
def project_detail(slug):
    project = published_projects().filter(Project.slug == slug).first()
    if not project:
        abort(404)
    related = (
        published_projects().filter(Project.id != project.id)
        .order_by(Project.is_featured.desc(), Project.id.desc()).limit(3).all()
    )
    return render_template("public/project_detail.html", project=project, related=related, saved=saved_ids())


@bp.get("/services")
def services():
    return render_template("public/services.html", services=active_services().all())


@bp.get("/services/<slug>")
def service_detail(slug):
    service = active_services().filter(Service.slug == slug).first()
    if not service:
        abort(404)
    others = active_services().filter(Service.id != service.id).limit(3).all()
    return render_template("public/service_detail.html", service=service, others=others)


@bp.get("/contact")
def contact():
    return render_template("public/contact.html")


@bp.get("/estimator")
def estimator():
    return render_template("public/estimator.html")


@bp.get("/inspiration")
def inspiration():
    return render_template("public/inspiration.html")


@bp.get("/faq")
def faq():
    items = FAQ.query.filter_by(is_published=True).order_by(FAQ.sort_order, FAQ.id).all()
    return render_template("public/faq.html", faqs=items)


@bp.get("/track")
def track():
    return render_template("public/track.html")


# ---- public api -------------------------------------------------------

@bp.get("/api/categories")
def api_categories():
    rows = Category.query.order_by(Category.sort_order, Category.name).all()
    return ok([c.to_dict() for c in rows])


@bp.get("/api/projects")
def api_projects():
    query = published_projects()
    category = request.args.get("category", "").strip()
    if category and category != "all":
        query = query.join(project_categories).join(Category).filter(Category.slug == category)
    q = request.args.get("q", "").strip()[:80]
    if q:
        pat = like_pattern(q)
        query = query.filter(or_(
            Project.title.ilike(pat, escape="\\"), Project.location.ilike(pat, escape="\\"),
            Project.summary.ilike(pat, escape="\\"), Project.description.ilike(pat, escape="\\"),
        ))
    query = query.order_by(Project.is_featured.desc(), Project.completed_on.desc().nullslast(), Project.id.desc())

    page, per_page = page_args(default=12, maximum=48)
    total = query.count()
    rows = query.limit(per_page).offset((page - 1) * per_page).all()
    ids = saved_ids()
    return ok({
        "items": [p.to_dict(saved_ids=ids) for p in rows],
        "page": page, "per_page": per_page, "total": total,
        "pages": max((total + per_page - 1) // per_page, 1),
    })


@bp.get("/api/projects/<int:project_id>")
def api_project(project_id):
    project = published_projects().filter(Project.id == project_id).first()
    if not project:
        return fail("Project not found.", 404)
    return ok(project.to_dict(detail=True, saved_ids=saved_ids()))


@bp.get("/api/services")
def api_services():
    return ok([s.to_dict() for s in active_services().all()])


@bp.get("/api/faqs")
def api_faqs():
    rows = FAQ.query.filter_by(is_published=True).order_by(FAQ.sort_order, FAQ.id).all()
    return ok([f.to_dict() for f in rows])


@bp.get("/api/inspiration")
def api_inspiration():
    base = InspirationItem.query.filter_by(is_published=True)
    query = base
    for field in ("room", "style", "color"):
        value = request.args.get(field, "").strip()
        if value:
            query = query.filter(getattr(InspirationItem, field) == value)
    category = request.args.get("category", "").strip()
    if category:
        query = query.join(Category, InspirationItem.category_id == Category.id).filter(Category.slug == category)
    q = request.args.get("q", "").strip()[:80]
    if q:
        pat = like_pattern(q)
        query = query.filter(or_(
            InspirationItem.title.ilike(pat, escape="\\"), InspirationItem.room.ilike(pat, escape="\\"),
            InspirationItem.style.ilike(pat, escape="\\"), InspirationItem.color.ilike(pat, escape="\\"),
        ))
    items = query.order_by(InspirationItem.id.desc()).limit(120).all()

    def distinct(column):
        return sorted({v for (v,) in base.with_entities(column).distinct() if v})

    return ok({
        "items": [i.to_dict() for i in items],
        "facets": {
            "room": distinct(InspirationItem.room),
            "style": distinct(InspirationItem.style),
            "color": distinct(InspirationItem.color),
            "category": [c.to_dict() for c in Category.query.order_by(Category.sort_order, Category.name)],
        },
    })


@bp.get("/api/settings/public")
def api_public_settings():
    s = get_settings()
    keys = ("studio_name", "contact_email", "contact_phone", "address", "working_hours")
    return ok({k: s.get(k) for k in keys})


@bp.get("/api/estimator/options")
def api_estimator_options():
    return ok(estimator_service.form_options())


@bp.post("/api/estimate")
@rate_limit("30/hour", "estimate")
def api_estimate():
    f = Fields(payload())
    opts = estimator_service.form_options()
    keys = lambda group: [o["key"] for o in opts.get(group, [])]  # noqa: E731
    f.choice("property_type", keys("rate"), "Property type")
    f.integer("size_sqft", "Property size", required=True, minimum=100, maximum=100000)
    f.integer("bedrooms", "Bedrooms", required=True, minimum=0, maximum=12)
    f.choice("kitchen", keys("kitchen"), "Kitchen")
    f.choice("quality", keys("quality"), "Material quality")
    f.choice("design", keys("design"), "Design category")
    if not f.ok:
        return fail("Please check the form.", 422, f.errors)
    c = f.clean
    try:
        result = estimator_service.estimate(
            c["property_type"], c["size_sqft"], c["bedrooms"], c["kitchen"], c["quality"], c["design"]
        )
    except estimator_service.EstimateError as err:
        return fail(str(err), 422)
    return ok(result)


@bp.get("/robots.txt")
def robots():
    lines = ["User-agent: *", "Disallow: /admin", "Disallow: /api/", "Disallow: /account", f"Sitemap: {url_for('public.sitemap', _external=True)}"]
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


@bp.get("/sitemap.xml")
def sitemap():
    pages = [url_for(ep, _external=True) for ep in (
        "public.home", "public.about", "public.portfolio", "public.services", "public.contact",
        "public.estimator", "public.inspiration", "public.faq", "bookings.book_page")]
    pages += [url_for("public.project_detail", slug=p.slug, _external=True) for p in published_projects().all()]
    body = "".join(f"<url><loc>{u}</loc></url>" for u in pages)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'
    return Response(xml, mimetype="application/xml")
