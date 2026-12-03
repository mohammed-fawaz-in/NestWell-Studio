import pytest

from .conftest import admin_client, customer_client

ADMIN_GETS = ["/api/admin/dashboard", "/api/admin/bookings", "/api/admin/enquiries", "/api/admin/customers",
              "/api/admin/projects", "/api/admin/activity-logs", "/api/admin/settings", "/api/admin/services", "/api/admin/staff"]


@pytest.mark.parametrize("url", ADMIN_GETS + ["/api/customer/profile", "/api/customer/bookings", "/api/customer/messages"])
def test_anonymous_gets_401(client, url):
    assert client.get(url).status_code == 401


@pytest.mark.parametrize("url", ADMIN_GETS)
def test_customer_gets_403_on_admin_endpoints(app, customer, url):
    assert customer_client(app, "alice@example.com").get(url).status_code == 403


def test_staff_limits(app, staff):
    c = admin_client(app, "staff@example.com")
    assert c.get("/api/admin/bookings").status_code == 200
    assert c.get("/api/admin/enquiries").status_code == 200
    for url in ("/api/admin/customers", "/api/admin/settings", "/api/admin/activity-logs", "/api/admin/staff", "/api/admin/projects"):
        assert c.get(url).status_code == 403, url
    assert c.post("/api/admin/services", json={"name": "x"}).status_code == 403


def test_admin_cannot_manage_staff_but_super_can(app, admin, superadmin):
    assert admin_client(app, "admin@example.com").get("/api/admin/staff").status_code == 403
    assert admin_client(app, "root@example.com").get("/api/admin/staff").status_code == 200


def test_customer_cannot_reach_admin_pages(app, client, customer):
    assert client.get("/admin").status_code == 302          # anonymous: sent to admin login
    c = customer_client(app, "alice@example.com")
    assert c.get("/admin").status_code == 403
    assert c.get("/admin/customers").status_code == 403


def test_staff_cannot_open_customer_dashboard(app, staff):
    assert admin_client(app, "staff@example.com").get("/account").status_code == 403


def test_super_admin_cannot_change_own_role(app, superadmin):
    c = admin_client(app, "root@example.com")
    res = c.put(f"/api/admin/staff/{superadmin.id}", json={"role": "staff"})
    assert res.status_code == 409


def test_security_headers_present(client):
    res = client.get("/")
    assert "Content-Security-Policy" in res.headers and res.headers["X-Content-Type-Options"] == "nosniff"
