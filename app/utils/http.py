from flask import jsonify, request


def ok(data=None, message=None, status=200, **extra):
    body = {"ok": True}
    if data is not None:
        body["data"] = data
    if message:
        body["message"] = message
    body.update(extra)
    return jsonify(body), status


def fail(message, status=400, errors=None, **extra):
    body = {"ok": False, "error": message}
    if errors:
        body["errors"] = errors
    body.update(extra)
    return jsonify(body), status


def payload():
    # json for fetch calls, plain form fields for multipart uploads
    if request.is_json:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}
    return request.form.to_dict()


def page_args(default=20, maximum=100):
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    per_page = request.args.get("per_page", default, type=int) or default
    return page, min(max(per_page, 1), maximum)


def paged(query, serialise, default=20):
    page, per_page = page_args(default)
    total = query.count()
    rows = query.limit(per_page).offset((page - 1) * per_page).all()
    return {
        "items": [serialise(r) for r in rows],
        "page": page,
        "per_page": per_page,
        "total": total,
        "pages": max((total + per_page - 1) // per_page, 1),
    }
