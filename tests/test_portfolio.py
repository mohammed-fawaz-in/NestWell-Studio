import io
import os

from app.extensions import db
from app.models import Category, Project, ProjectImage

from .conftest import admin_client, customer_client, png_bytes


def create_project(c, title="Harbour Flat", published="true", **extra):
    cat = Category.query.first()
    data = {"title": title, "summary": "A calm flat", "location": "Mangaluru", "property_size_sqft": "1100",
            "completed_on": "2024-05-01", "is_published": published, "category_ids": [str(cat.id)],
            "materials": "Oak\nLime plaster", "gallery": [(png_bytes(), "one.png"), (png_bytes(), "two.png")]}
    data.update(extra)
    return c.post("/api/admin/projects", data=data, content_type="multipart/form-data")


def test_admin_creates_project_with_images(app, admin):
    c = admin_client(app, "admin@example.com")
    res = create_project(c)
    assert res.status_code == 201
    p = res.get_json()["data"]
    assert p["slug"] == "harbour-flat" and len(p["images"]) == 2 and p["materials"] == ["Oak", "Lime plaster"]
    # files were really written, under generated names rather than the uploaded ones
    names = [i["filename"] for i in p["images"]]
    assert all(os.path.exists(os.path.join(app.config["UPLOAD_FOLDER"], n)) for n in names)
    assert "one" not in names[0] and names[0].endswith(".jpg")


def test_public_sees_only_published_projects(app, client, admin):
    c = admin_client(app, "admin@example.com")
    create_project(c, "Visible", "true")
    create_project(c, "Draft", "false")
    items = client.get("/api/projects").get_json()["data"]["items"]
    assert [p["title"] for p in items] == ["Visible"]
    assert client.get("/portfolio/draft").status_code == 404
    assert client.get("/portfolio/visible").status_code == 200


def test_filtering_and_search(app, client, admin):
    c = admin_client(app, "admin@example.com")
    create_project(c, "Harbour Flat")
    create_project(c, "Hill Villa", location="Udupi")
    get = lambda qs: client.get(f"/api/projects?{qs}").get_json()["data"]["total"]
    assert get("") == 2 and get("category=residential") == 2 and get("category=commercial") == 0
    assert get("q=udupi") == 1 and get("q=100%25") == 0     # a literal % must not act as a wildcard


def test_update_unpublish_and_delete(app, client, admin):
    c = admin_client(app, "admin@example.com")
    pid = create_project(c).get_json()["data"]["id"]
    res = c.put(f"/api/admin/projects/{pid}", data={"title": "Renamed", "is_published": "false", "is_featured": "true"},
                content_type="multipart/form-data")
    assert res.status_code == 200 and res.get_json()["data"]["title"] == "Renamed"
    assert client.get("/api/projects").get_json()["data"]["total"] == 0
    assert c.delete(f"/api/admin/projects/{pid}").status_code == 200
    assert c.get(f"/api/admin/projects/{pid}").status_code == 404
    assert Project.query.get(pid).deleted_at is not None


def test_remove_image_and_before_after(app, admin):
    c = admin_client(app, "admin@example.com")
    p = create_project(c, before=(png_bytes(), "b.png"), after=(png_bytes(), "a.png")).get_json()["data"]
    assert p["before"] and p["after"]
    gone = [i for i in p["images"] if i["kind"] == "gallery"][0]
    res = c.put(f"/api/admin/projects/{p['id']}", data={"remove_image_ids": str(gone["id"])}, content_type="multipart/form-data")
    assert len(res.get_json()["data"]["images"]) == 3
    assert not os.path.exists(os.path.join(app.config["UPLOAD_FOLDER"], gone["filename"]))


def test_upload_validation(app, admin):
    c = admin_client(app, "admin@example.com")
    bad_type = create_project(c, gallery=[(io.BytesIO(b"hello"), "notes.txt")])
    assert bad_type.status_code == 422
    fake_image = create_project(c, gallery=[(io.BytesIO(b"<?php echo 1;"), "shell.jpg")])
    assert fake_image.status_code == 422                       # right extension, not an image
    too_big = create_project(c, gallery=[(io.BytesIO(b"0" * (7 * 1024 * 1024)), "huge.png")])
    assert too_big.status_code == 422
    assert Project.query.count() == 0 and os.listdir(app.config["UPLOAD_FOLDER"]) == []   # nothing half-saved


def test_project_validation_and_permissions(app, admin, customer):
    c = admin_client(app, "admin@example.com")
    assert c.post("/api/admin/projects", data={"title": ""}, content_type="multipart/form-data").status_code == 422
    assert c.post("/api/admin/projects", data={"title": "X", "completed_on": "31/12/2024"}, content_type="multipart/form-data").status_code == 422
    cust = customer_client(app, "alice@example.com")
    assert cust.post("/api/admin/projects", data={"title": "Nope"}, content_type="multipart/form-data").status_code == 403


def test_generic_crud_services_testimonials_faqs(app, admin):
    c = admin_client(app, "admin@example.com")
    s = c.post("/api/admin/services", data={"name": "Renovations", "is_active": "true"}, content_type="multipart/form-data")
    assert s.status_code == 201 and s.get_json()["data"]["slug"] == "renovations"
    sid = s.get_json()["data"]["id"]
    assert c.put(f"/api/admin/services/{sid}", data={"is_active": "false"}, content_type="multipart/form-data").get_json()["data"]["is_active"] is False
    assert c.delete(f"/api/admin/services/{sid}").status_code == 200
    assert sid not in [x["id"] for x in c.get("/api/admin/services").get_json()["data"]]

    t = c.post("/api/admin/testimonials", json={"author_name": "A. Client", "content": "Lovely work throughout.", "rating": 5})
    assert t.status_code == 201
    assert c.post("/api/admin/testimonials", json={"author_name": "A", "content": "short", "rating": 9}).status_code == 422
    assert c.post("/api/admin/faqs", json={"question": "Q?", "answer": "A."}).status_code == 201
