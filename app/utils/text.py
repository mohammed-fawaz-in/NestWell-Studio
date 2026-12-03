import re
import secrets
import unicodedata

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I, people read these out over the phone


def slugify(value, fallback="item"):
    value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value[:80] or fallback


def unique_slug(model, base, exclude_id=None):
    # checks soft-deleted rows too, the unique constraint doesn't care that they're "deleted"
    slug = slugify(base)
    candidate, n = slug, 2
    while True:
        query = model.query.filter(model.slug == candidate)
        if exclude_id:
            query = query.filter(model.id != exclude_id)
        if not query.first():
            return candidate
        candidate = f"{slug}-{n}"
        n += 1


def new_reference(prefix, model, column="reference"):
    while True:
        ref = f"{prefix}-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if not model.query.filter(getattr(model, column) == ref).first():
            return ref


def csv_safe(value):
    # stops =cmd|... style formulas running when someone opens the export in Excel
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in "=+-@\t\r":
        return "'" + text
    return text


def indian_group(number):
    """12345678 -> 1,23,45,678"""
    s = str(int(number))
    sign = "-" if s.startswith("-") else ""
    s = s.lstrip("-")
    if len(s) <= 3:
        return sign + s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return sign + ",".join(parts) + "," + tail
