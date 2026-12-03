"""Sample content so a fresh install doesn't look empty.

Everything here is placeholder: illustrations drawn with Pillow (not photography), sample
testimonials, sample team. Replace it from the admin panel before going live.
"""
import os
import random
from datetime import date

from PIL import Image, ImageDraw, ImageFilter

from . import photos
from .extensions import db
from .models import (
    FAQ, Category, InspirationItem, PricingRule, Project, ProjectImage, ProjectMaterial, Service, TeamMember,
    Testimonial,
)
from .services.auth_service import ensure_roles
from .utils.text import slugify

PALETTES = {
    "warm": [(233, 226, 215), (186, 160, 132), (150, 128, 104), (92, 80, 68), (250, 244, 228)],
    "stone": [(222, 220, 214), (170, 166, 156), (120, 116, 108), (64, 62, 58), (246, 246, 240)],
    "sand": [(238, 228, 210), (200, 170, 130), (168, 140, 104), (112, 88, 64), (255, 246, 224)],
    "sage": [(220, 224, 212), (164, 160, 134), (112, 128, 104), (70, 82, 66), (248, 248, 236)],
    "ink": [(70, 72, 74), (48, 46, 46), (150, 132, 104), (200, 190, 170), (232, 226, 208)],
    "clay": [(228, 206, 190), (176, 140, 116), (150, 96, 74), (98, 62, 48), (252, 238, 220)],
    "dull": [(190, 186, 178), (150, 146, 138), (120, 118, 112), (96, 94, 90), (214, 214, 206)],
}


def _shade(color, k):
    return tuple(max(0, min(255, int(c * k))) for c in color)


def draw_room(path, palette_name, seed, kind="living", size=(1600, 1067), cluttered=False):
    rnd = random.Random(seed)
    w, h = size
    wall, floor, furn, accent, light = PALETTES[palette_name]
    img = Image.new("RGB", size, wall)
    d = ImageDraw.Draw(img)
    horizon = int(h * 0.66)

    for y in range(horizon):
        d.line([(0, y), (w, y)], fill=_shade(wall, 1 - 0.10 * y / horizon))
    for y in range(horizon, h):
        d.line([(0, y), (w, y)], fill=_shade(floor, 0.92 + 0.14 * (y - horizon) / (h - horizon)))
    d.rectangle([0, horizon - 14, w, horizon], fill=_shade(wall, 0.88))

    # window with a soft patch of light falling on the floor
    ww, wh = int(w * 0.2), int(h * 0.4)
    wx, wy = rnd.randint(int(w * 0.55), int(w * 0.72)), int(h * 0.1)
    d.rectangle([wx, wy, wx + ww, wy + wh], fill=light)
    d.rectangle([wx, wy, wx + ww, wy + wh], outline=_shade(wall, 0.7), width=8)
    d.line([(wx + ww // 2, wy), (wx + ww // 2, wy + wh)], fill=_shade(wall, 0.7), width=6)
    beam = Image.new("RGBA", size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    bd.polygon([(wx, wy + wh), (wx + ww, wy + wh), (wx + ww - int(w * 0.22), h), (wx - int(w * 0.5), h)],
               fill=(255, 248, 230, 52))

    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)

    def block(x, y, bw, bh, color, radius=18):
        sd.ellipse([x - 20, y + bh - 14, x + bw + 20, y + bh + 26], fill=(0, 0, 0, 55))
        return (x, y, bw, bh, color, radius)

    items = []
    if kind == "bedroom":
        bx, by, bw = int(w * 0.12), horizon - int(h * 0.1), int(w * 0.42)
        items += [block(bx, by - int(h * 0.1), bw, int(h * 0.16), _shade(furn, 0.8)),  # headboard
                  block(bx - 10, by, bw + 20, int(h * 0.17), furn),
                  block(bx + 20, by - 18, int(bw * 0.4), int(h * 0.07), _shade(light, 0.95), 24),
                  block(bx + int(bw * 0.55), by - 18, int(bw * 0.4), int(h * 0.07), _shade(light, 0.95), 24)]
        items.append(block(bx + bw + 40, horizon - int(h * 0.1), int(w * 0.07), int(h * 0.1), accent, 8))
    elif kind == "kitchen":
        top = int(h * 0.28)
        items.append(block(int(w * 0.04), top, int(w * 0.44), int(h * 0.2), _shade(furn, 0.9), 6))  # wall units
        items.append(block(int(w * 0.04), horizon - int(h * 0.2), int(w * 0.5), int(h * 0.2), furn, 6))  # base units
        items.append(block(int(w * 0.04), horizon - int(h * 0.215), int(w * 0.5), int(h * 0.02), accent, 2))  # worktop
        items.append(block(int(w * 0.18), horizon + int(h * 0.04), int(w * 0.3), int(h * 0.15), accent, 10))  # island
    elif kind == "office":
        dx, dw = int(w * 0.1), int(w * 0.46)
        items.append(block(dx, horizon - int(h * 0.12), dw, int(h * 0.025), accent, 4))
        items.append(block(dx + 30, horizon - int(h * 0.095), 20, int(h * 0.095), furn, 2))
        items.append(block(dx + dw - 50, horizon - int(h * 0.095), 20, int(h * 0.095), furn, 2))
        items.append(block(dx + int(dw * 0.35), horizon - int(h * 0.26), int(dw * 0.3), int(h * 0.14), _shade(furn, 0.6), 8))
        items.append(block(dx + int(dw * 0.4), horizon + 10, int(dw * 0.2), int(h * 0.12), furn, 30))
    else:
        sx, sw = int(w * rnd.uniform(0.08, 0.22)), int(w * rnd.uniform(0.34, 0.42))
        items.append(block(sx, horizon - int(h * 0.19), sw, int(h * 0.1), _shade(furn, 0.85), 26))  # back
        items.append(block(sx - 20, horizon - int(h * 0.12), sw + 40, int(h * 0.13), furn, 26))      # seat
        items.append(block(sx + sw + 70, horizon + int(h * 0.02), int(w * 0.12), int(h * 0.06), accent, 12))  # table

    # rug, art and a pendant make it read as a room rather than a diagram
    rug = [int(w * 0.1), horizon + int(h * 0.1), int(w * 0.62), horizon + int(h * 0.24)]
    d.ellipse(rug, fill=_shade(floor, 0.82))
    for i in range(2):
        ax = int(w * 0.14) + i * int(w * 0.1)
        d.rectangle([ax, int(h * 0.18), ax + int(w * 0.07), int(h * 0.18) + int(h * 0.2)], fill=_shade(accent, 1.0 - 0.15 * i))
    px = int(w * 0.5)
    d.line([(px, 0), (px, int(h * 0.12))], fill=_shade(accent, 0.7), width=3)
    d.ellipse([px - 46, int(h * 0.12), px + 46, int(h * 0.12) + 60], fill=light)

    base = Image.alpha_composite(Image.alpha_composite(img.convert("RGBA"), beam), shadow)
    d = ImageDraw.Draw(base)
    for x, y, bw, bh, color, radius in items:
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=radius, fill=color)
    # plant
    leaf = _shade((110, 130, 100), 0.9)
    for _ in range(7):
        lx, ly = int(w * 0.9) + rnd.randint(-40, 40), horizon - rnd.randint(60, 260)
        d.ellipse([lx - 26, ly - 50, lx + 26, ly + 50], fill=leaf)
    d.rectangle([int(w * 0.9) - 30, horizon - 40, int(w * 0.9) + 30, horizon + 30], fill=_shade(accent, 0.8))
    if cluttered:
        for _ in range(14):
            cx, cy = rnd.randint(40, w - 120), rnd.randint(horizon, h - 80)
            d.rectangle([cx, cy, cx + rnd.randint(40, 120), cy + rnd.randint(30, 80)], fill=_shade(furn, rnd.uniform(0.6, 1.2)))

    out = base.convert("RGB")
    grain = Image.effect_noise(size, 14).convert("RGB")
    out = Image.blend(out, grain, 0.03).filter(ImageFilter.GaussianBlur(0.6))
    out.save(path, "JPEG", quality=84, optimize=True)


SERVICES = [
    ("Complete home interiors", "From layout to final styling, one team and one timeline.",
     "We design and deliver the whole home: space planning, lighting, joinery, materials, furniture and styling. You get one point of contact, a fixed design timeline and regular site reviews."),
    ("Modular kitchens", "Kitchens planned around how you actually cook.",
     "Workflow-first kitchen layouts with factory-finished modules, quality hardware and proper ventilation planning. We detail storage for your own equipment, not generic catalogue boxes."),
    ("Bedroom interiors", "Calm rooms that make mornings and nights easier.",
     "Beds, wardrobes, study corners and lighting designed together so the room stays uncluttered. We pay a lot of attention to acoustics, blackout and bedside details."),
    ("Living room interiors", "The room everyone ends up in, done properly.",
     "Seating plans, media walls, lighting layers and storage that hides the everyday mess. We start from how many people use the room and how, then pick materials."),
    ("Office interiors", "Workplaces people don't mind spending the day in.",
     "Layouts for focus and collaboration, acoustics, branded details and furniture that handles a full working day. We work around your operating hours to limit disruption."),
    ("Renovations", "Upgrade a space without starting from scratch.",
     "Surveys, strip-out, services upgrades and refits with a clear scope and a weekly progress report. We tell you early when something hidden behind a wall changes the plan."),
    ("Custom furniture", "One-off pieces built to fit the room and the person.",
     "Tables, wardrobes, shelving and seating drawn for your space and made by workshops we have worked with for years. You see drawings and material samples before anything is cut."),
    ("Interior consultations", "A focused session when you just need a clear direction.",
     "A one-to-one session to review your plans, budget and ideas. You leave with a priorities list, rough costs and honest advice on what to do yourself and what to hand over."),
]

PROJECTS = [
    ("Harbour View Apartment", "Mangaluru, Karnataka", 1450, "warm", "living", ["Residential", "Modern"], True,
     ["Oak veneer", "Lime plaster", "Brushed brass", "Terrazzo"]),
    ("The Quiet House", "Bengaluru, Karnataka", 3200, "stone", "living", ["Residential", "Minimalist"], True,
     ["Micro-cement", "Walnut", "Natural stone", "Linen"]),
    ("Atelier Workspace", "Mumbai, Maharashtra", 5200, "ink", "office", ["Commercial", "Contemporary"], True,
     ["Acoustic felt", "Blackened steel", "Engineered oak"]),
    ("Courtyard Villa", "Udupi, Karnataka", 4100, "sand", "bedroom", ["Residential", "Luxury"], True,
     ["Teak", "Italian marble", "Handwoven cane", "Bronze"]),
    ("Sage Kitchen", "Kochi, Kerala", 380, "sage", "kitchen", ["Residential", "Contemporary"], False,
     ["Fluted oak", "Quartz", "Matte laminate"]),
    ("Corner Studio Cafe", "Pune, Maharashtra", 1800, "clay", "living", ["Commercial", "Modern"], False,
     ["Reclaimed timber", "Terracotta tile", "Powder-coated steel"]),
]

FAQS = [
    ("How does the consultation work?", "Book a slot online. We talk through your space, budget and timeline, then follow up by email with the next steps and a fee proposal if you want to proceed."),
    ("How long does a typical project take?", "A full home usually takes three to five months from first sketch to handover, depending on size and how much joinery is custom. We give you a dated schedule before you commit."),
    ("How do you price projects?", "Either a fixed design fee plus a clearly itemised execution budget, or a single package for smaller jobs. The estimator on this site gives a rough range only; final prices come after a site visit and a written brief."),
    ("Do you work outside the city?", "Yes for larger projects. Travel and site supervision are quoted separately so there are no surprises."),
    ("Can I make changes once work has started?", "Small changes are fine early on. Later changes can affect cost and timeline, and we tell you exactly how before anyone starts work."),
]

PRICING = [
    ("rate", "apartment", "Apartment", 1800), ("rate", "villa", "Villa", 2200),
    ("rate", "independent_house", "Independent house", 2000), ("rate", "office", "Office", 1600),
    ("rate", "retail", "Retail / hospitality", 2400), ("rate", "other", "Other", 1900),
    ("quality", "standard", "Standard", 1.0), ("quality", "premium", "Premium", 1.35), ("quality", "luxury", "Luxury", 1.8),
    ("design", "modern", "Modern", 1.0), ("design", "minimalist", "Minimalist", 0.95),
    ("design", "contemporary", "Contemporary", 1.05), ("design", "luxury", "Luxury", 1.3),
    ("kitchen", "none", "No kitchen", 0), ("kitchen", "basic", "Basic modular", 250000),
    ("kitchen", "modular", "Modular", 450000), ("kitchen", "premium", "Premium", 800000),
    ("extra", "bedroom", "Per bedroom (wardrobes, bed, lighting)", 90000),
]

INSPIRATION = [
    ("Oak and plaster living room", "Living room", "Modern", "Warm neutral", "warm", "living"),
    ("Sage bedroom with linen", "Bedroom", "Minimalist", "Green", "sage", "bedroom"),
    ("Dark timber home office", "Office", "Contemporary", "Charcoal", "ink", "office"),
    ("Sand toned kitchen", "Kitchen", "Modern", "Warm neutral", "sand", "kitchen"),
    ("Stone and light lounge", "Living room", "Minimalist", "Grey", "stone", "living"),
    ("Terracotta reading corner", "Living room", "Contemporary", "Terracotta", "clay", "living"),
    ("Quiet guest bedroom", "Bedroom", "Minimalist", "Warm neutral", "stone", "bedroom"),
    ("Brass and marble suite", "Bedroom", "Luxury", "Cream", "sand", "bedroom"),
    ("Green fluted kitchen", "Kitchen", "Contemporary", "Green", "sage", "kitchen"),
    ("Studio workspace", "Office", "Modern", "Grey", "stone", "office"),
    ("Evening lounge", "Living room", "Luxury", "Charcoal", "ink", "living"),
    ("Clay toned dining", "Kitchen", "Modern", "Terracotta", "clay", "kitchen"),
]


def _img(folder, name, palette, seed, kind, size=(1600, 1067), cluttered=False):
    if not cluttered:
        real = photos.pick(folder, kind, seed)  # None when photos weren't downloaded
        if real:
            return real
    filename = f"seed-{name}.jpg"
    draw_room(os.path.join(folder, filename), palette, seed, kind, size, cluttered)
    return filename


def run(app):
    folder = app.config["UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)
    ensure_roles()
    created = []

    if Category.query.count() == 0:
        for i, name in enumerate(("Residential", "Commercial", "Modern", "Minimalist", "Luxury", "Contemporary")):
            db.session.add(Category(name=name, slug=slugify(name), sort_order=i))
        db.session.commit()
        created.append("categories")
    cats = {c.name: c for c in Category.query.all()}

    if Service.query.count() == 0:
        for i, (name, short, long) in enumerate(SERVICES):
            db.session.add(Service(
                name=name, slug=slugify(name), short_description=short, description=long, sort_order=i,
                image=_img(folder, f"service-{i}", ["warm", "sand", "sage", "stone", "ink", "clay", "warm", "stone"][i],
                           100 + i, ["living", "kitchen", "bedroom", "living", "office", "living", "office", "living"][i],
                           (1200, 800)),
            ))
        db.session.commit()
        created.append("services")

    if Project.query.count() == 0:
        for i, (title, loc, size, pal, kind, cat_names, featured, mats) in enumerate(PROJECTS):
            project = Project(
                title=title, slug=slugify(title), location=loc, property_size_sqft=size,
                summary=f"A {', '.join(c.lower() for c in cat_names)} project in {loc.split(',')[0]}.",
                description=(
                    f"Sample description for {title}. Replace this in Admin → Portfolio with the real brief, "
                    "the design decisions you made, and what the client said they needed."
                ),
                completed_on=date(2024 - (i % 3), 3 + i, 15), is_featured=featured, is_published=True,
                categories=[cats[n] for n in cat_names if n in cats],
                materials=[ProjectMaterial(name=m) for m in mats],
            )
            for j, (p, k) in enumerate([(pal, kind), (pal, "living" if kind != "living" else "bedroom"), ("stone", kind)]):
                project.images.append(ProjectImage(
                    filename=_img(folder, f"project-{i}-{j}", p, 200 + i * 10 + j, k), kind="gallery",
                    alt_text=f"{title}, view {j + 1}", sort_order=j,
                ))
            if i < 2:  # two projects get a before/after pair for the slider
                after = _img(folder, f"project-{i}-after", pal, 300 + i, kind)
                if after.startswith("photo-"):
                    before = photos.make_before(folder, after, f"photo-before-{i}.jpg")
                else:
                    before = _img(folder, f"project-{i}-before", "dull", 300 + i, kind, cluttered=True)
                project.images.append(ProjectImage(filename=before, kind="before", alt_text=f"{title}, before"))
                project.images.append(ProjectImage(filename=after, kind="after", alt_text=f"{title}, after"))
            db.session.add(project)
        db.session.commit()
        created.append("projects")

    # testimonials and team are left empty on purpose. Invented quotes and invented staff are
    # worse than a missing section, and both sections hide themselves until you add real ones.
    if FAQ.query.count() == 0:
        for i, (q, a) in enumerate(FAQS):
            db.session.add(FAQ(question=q, answer=a, sort_order=i))
        created.append("faqs")
    if PricingRule.query.count() == 0:
        for i, (group, key, label, value) in enumerate(PRICING):
            db.session.add(PricingRule(group=group, key=key, label=label, value=value, sort_order=i))
        created.append("pricing rules")
    if InspirationItem.query.count() == 0:
        for i, (title, room, style, color, pal, kind) in enumerate(INSPIRATION):
            cat = cats.get("Luxury" if style == "Luxury" else style)
            db.session.add(InspirationItem(
                title=title, room=room, style=style, color=color, category_id=cat.id if cat else None,
                image=_img(folder, f"inspo-{i}", pal, 500 + i, kind, (1000, 1250)),
            ))
        created.append("inspiration")
    db.session.commit()
    return created


SERVICE_KINDS = ["living", "kitchen", "bedroom", "living", "office", "living", "office", "living"]


def swap_in_photos(app):
    """Point already-seeded rows at the real photos. Only touches images the seed made (seed-*.jpg)."""
    folder = app.config["UPLOAD_FOLDER"]
    changed = 0

    def drawn(name):
        return bool(name) and name.startswith("seed-")

    for i, svc in enumerate(Service.query.order_by(Service.sort_order, Service.id).all()):
        new = photos.pick(folder, SERVICE_KINDS[i % len(SERVICE_KINDS)], 100 + i)
        if drawn(svc.image) and new:
            svc.image, changed = new, changed + 1

    for i, (title, _loc, _size, _pal, kind, *_rest) in enumerate(PROJECTS):
        project = Project.query.filter_by(title=title).first()
        if not project:
            continue
        after_name = None
        for img in project.images:
            if not drawn(img.filename):
                continue
            if img.kind == "gallery":
                k = [kind, "living" if kind != "living" else "bedroom", kind][img.sort_order % 3]
                new = photos.pick(folder, k, 200 + i * 10 + img.sort_order)
            elif img.kind == "after":
                new = photos.pick(folder, kind, 300 + i)
                after_name = new
            else:
                new = None
            if new:
                img.filename, changed = new, changed + 1
        for img in project.images:
            if img.kind == "before" and drawn(img.filename) and after_name:
                img.filename, changed = photos.make_before(folder, after_name, f"photo-before-{i}.jpg"), changed + 1

    for title, _room, _style, _color, _pal, kind in INSPIRATION:
        item = InspirationItem.query.filter_by(title=title).first()
        if item and drawn(item.image):
            idx = [t[0] for t in INSPIRATION].index(title)
            new = photos.pick(folder, kind, 500 + idx)
            if new:
                item.image, changed = new, changed + 1

    for member in TeamMember.query.all():
        if drawn(member.photo):
            member.photo, changed = None, changed + 1

    db.session.commit()
    return changed


def clear_samples():
    """Delete the placeholder testimonials/team from databases seeded by older versions."""
    gone = 0
    for t in Testimonial.query.filter(Testimonial.author_name.like("Sample client%")).all():
        db.session.delete(t)
        gone += 1
    for m in TeamMember.query.filter(TeamMember.name.in_(["Principal designer", "Project architect", "Studio manager"])).all():
        db.session.delete(m)
        gone += 1
    db.session.commit()
    return gone
