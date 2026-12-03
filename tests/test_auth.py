from app.extensions import db
from app.models import PasswordResetToken, User
from app.models.base import utcnow
from datetime import timedelta

from .conftest import PASSWORD, login, make_user

GOOD = {"full_name": "New Person", "email": "new@example.com", "password": PASSWORD, "confirm_password": PASSWORD}


def test_register_creates_customer_and_signs_in(client, app):
    res = client.post("/api/auth/register", json=GOOD)
    assert res.status_code == 201
    user = User.query.filter_by(email="new@example.com").first()
    assert user.is_customer and user.password_hash != PASSWORD
    assert client.get("/api/customer/profile").status_code == 200


def test_register_rejects_bad_input(client):
    assert client.post("/api/auth/register", json={**GOOD, "email": "nope"}).status_code == 422
    assert client.post("/api/auth/register", json={**GOOD, "password": "short1", "confirm_password": "short1"}).status_code == 422
    assert client.post("/api/auth/register", json={**GOOD, "confirm_password": "Different123"}).status_code == 422
    res = client.post("/api/auth/register", json={**GOOD, "full_name": ""})
    assert res.status_code == 422 and "full_name" in res.get_json()["errors"]


def test_register_duplicate_email(client, customer):
    res = client.post("/api/auth/register", json={**GOOD, "email": "ALICE@example.com"})
    assert res.status_code == 409


def test_login_and_logout(client, customer):
    assert login(client, "alice@example.com").status_code == 200
    assert client.get("/api/customer/profile").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/customer/profile").status_code == 401


def test_wrong_password_and_unknown_user_look_the_same(client, customer):
    a = login(client, "alice@example.com", "Wrongpass1")
    b = login(client, "ghost@example.com", "Wrongpass1")
    assert a.status_code == b.status_code == 401
    assert a.get_json()["error"] == b.get_json()["error"]


def test_account_locks_after_repeated_failures(client, customer):
    for _ in range(5):
        login(client, "alice@example.com", "Wrongpass1")
    res = login(client, "alice@example.com")  # right password, but locked now
    assert res.status_code == 401 and "Too many" in res.get_json()["error"]


def test_suspended_account_cannot_log_in(client, app):
    make_user("gone@example.com", active=False)
    assert login(client, "gone@example.com").status_code == 401


def test_staff_cannot_use_customer_login_and_vice_versa(client, staff, customer):
    assert login(client, "staff@example.com").status_code == 401
    assert login(client, "alice@example.com", admin=True).status_code == 401


def test_forgot_password_never_reveals_accounts(client, customer):
    a = client.post("/api/auth/forgot-password", json={"email": "alice@example.com"})
    b = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert a.status_code == b.status_code == 200
    assert a.get_json()["message"] == b.get_json()["message"]


def test_password_reset_flow_and_single_use(client, app, customer):
    raw = PasswordResetToken.issue(customer, 1)
    db.session.commit()
    body = {"token": raw, "password": "Brandnew99", "confirm_password": "Brandnew99"}
    assert client.post("/api/auth/reset-password", json=body).status_code == 200
    assert login(client, "alice@example.com", "Brandnew99").status_code == 200
    assert client.post("/api/auth/reset-password", json=body).status_code == 400  # already used


def test_expired_reset_token_rejected(client, app, customer):
    raw = PasswordResetToken.issue(customer, 1)
    PasswordResetToken.query.update({"expires_at": utcnow() - timedelta(minutes=1)})
    db.session.commit()
    res = client.post("/api/auth/reset-password", json={"token": raw, "password": "Brandnew99", "confirm_password": "Brandnew99"})
    assert res.status_code == 400


def test_open_redirect_is_ignored(client, customer):
    res = client.post("/api/auth/login", json={"email": "alice@example.com", "password": PASSWORD, "next": "https://evil.example"})
    assert res.get_json()["data"]["redirect"] == "/account"
