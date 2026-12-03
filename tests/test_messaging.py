import pytest

from app.extensions import db
from app.models import Conversation, Message
from app.utils.security import reset_rate_limits

from .conftest import admin_client, customer_client

ENQ = {"email": "visitor@example.com", "message": "I'd like help with a two bedroom flat."}


def test_guest_enquiry_needs_no_account(client):
    res = client.post("/api/enquiries", json=ENQ)
    assert res.status_code == 201
    ref = res.get_json()["data"]["reference"]
    assert ref.startswith("ENQ-")
    convo = Conversation.query.filter_by(reference=ref).first()
    assert convo.source == "guest" and convo.user_id is None and len(convo.messages) == 1


def test_enquiry_validation(client):
    assert client.post("/api/enquiries", json={"message": "long enough message"}).status_code == 422       # no email
    assert client.post("/api/enquiries", json={"email": "visitor@example.com"}).status_code == 422          # no message
    assert client.post("/api/enquiries", json={**ENQ, "email": "bad"}).status_code == 422
    assert client.post("/api/enquiries", json={**ENQ, "message": "short"}).status_code == 422
    assert client.post("/api/enquiries", json={**ENQ, "phone": "abc"}).status_code == 422


def test_honeypot_swallows_bots(client):
    res = client.post("/api/enquiries", json={**ENQ, "website": "http://spam.example"})
    assert res.status_code == 201
    assert Conversation.query.count() == 0


def test_enquiry_rate_limit(app, client):
    app.config["RATELIMIT_ENABLED"] = True
    reset_rate_limits()
    codes = [client.post("/api/enquiries", json=ENQ).status_code for _ in range(6)]
    assert codes[:5] == [201] * 5 and codes[5] == 429


def test_admin_reads_and_replies_to_guest(app, client, staff):
    ref = client.post("/api/enquiries", json=ENQ).get_json()["data"]["reference"]
    c = admin_client(app, "staff@example.com")
    items = c.get("/api/admin/enquiries").get_json()["data"]["items"]
    assert items[0]["reference"] == ref and items[0]["unread"] == 1
    cid = items[0]["id"]

    detail = c.get(f"/api/admin/conversations/{cid}").get_json()["data"]
    assert detail["contact_email"] == "visitor@example.com"
    # opening it marked it read
    assert c.get("/api/admin/enquiries").get_json()["data"]["items"][0]["unread"] == 0

    reply = c.post(f"/api/admin/conversations/{cid}/reply", json={"body": "Happy to help, shall we talk Monday?"})
    assert reply.status_code == 201
    assert reply.get_json()["data"]["email_delivery"] == "not_configured"   # no SMTP in tests, and we say so
    assert Conversation.query.get(cid).status == "in_progress"


def test_admin_can_mark_unread_archive_and_filter(app, client, staff):
    client.post("/api/enquiries", json=ENQ)
    c = admin_client(app, "staff@example.com")
    cid = c.get("/api/admin/enquiries").get_json()["data"]["items"][0]["id"]
    c.get(f"/api/admin/conversations/{cid}")
    c.put(f"/api/admin/conversations/{cid}", json={"is_read": False})
    assert len(c.get("/api/admin/enquiries?unread=1").get_json()["data"]["items"]) == 1
    c.put(f"/api/admin/conversations/{cid}", json={"is_archived": True})
    assert c.get("/api/admin/enquiries").get_json()["data"]["items"] == []
    assert len(c.get("/api/admin/enquiries?archived=1").get_json()["data"]["items"]) == 1
    assert len(c.get("/api/admin/enquiries?q=visitor@example").get_json()["data"]["items"]) == 0  # archived hidden
    c.put(f"/api/admin/conversations/{cid}", json={"is_archived": False})
    assert len(c.get("/api/admin/enquiries?q=visitor@example").get_json()["data"]["items"]) == 1
    assert c.put(f"/api/admin/conversations/{cid}", json={"status": "bogus"}).status_code == 422


def test_cannot_delete_open_enquiry(app, client, admin):
    client.post("/api/enquiries", json=ENQ)
    c = admin_client(app, "admin@example.com")
    cid = c.get("/api/admin/enquiries").get_json()["data"]["items"][0]["id"]
    assert c.delete(f"/api/admin/conversations/{cid}").status_code == 409
    c.put(f"/api/admin/conversations/{cid}", json={"status": "resolved"})
    assert c.delete(f"/api/admin/conversations/{cid}").status_code == 200
    assert c.get(f"/api/admin/conversations/{cid}").status_code == 404
    assert Conversation.query.get(cid).deleted_at is not None   # soft delete


def test_customer_messaging_round_trip(app, customer, staff):
    cust = customer_client(app, "alice@example.com")
    sent = cust.post("/api/customer/messages", json={"subject": "Kitchen", "body": "Can you do a galley kitchen?"})
    assert sent.status_code == 201
    cid = sent.get_json()["data"]["conversation_id"]

    s = admin_client(app, "staff@example.com")
    assert s.post(f"/api/admin/conversations/{cid}/reply", json={"body": "Yes, we can."}).status_code == 201

    listing = cust.get("/api/customer/messages").get_json()["data"]
    assert listing["unread_total"] == 1
    thread = cust.get(f"/api/customer/messages/{cid}").get_json()["data"]
    assert [m["sender_type"] for m in thread["messages"]] == ["customer", "staff"]
    assert cust.get("/api/customer/messages").get_json()["data"]["unread_total"] == 0   # reading cleared it

    assert cust.post("/api/customer/messages", json={"conversation_id": cid, "body": "Great, thanks"}).status_code == 201
    assert len(cust.get(f"/api/customer/messages/{cid}").get_json()["data"]["messages"]) == 3


def test_customers_cannot_read_each_others_conversations(app, customer, other_customer):
    alice = customer_client(app, "alice@example.com")
    cid = alice.post("/api/customer/messages", json={"body": "Private question about my home"}).get_json()["data"]["conversation_id"]
    bob = customer_client(app, "bob@example.com")
    assert bob.get(f"/api/customer/messages/{cid}").status_code == 404
    assert bob.post("/api/customer/messages", json={"conversation_id": cid, "body": "hello"}).status_code == 404
    assert bob.get("/api/customer/messages").get_json()["data"]["conversations"] == []


def test_guest_conversations_never_leak_to_customers(app, client, customer):
    client.post("/api/enquiries", json={"email": "alice@example.com", "message": "Written as a guest, same email"})
    alice = customer_client(app, "alice@example.com")
    assert alice.get("/api/customer/messages").get_json()["data"]["conversations"] == []


def test_empty_reply_rejected(app, client, staff):
    client.post("/api/enquiries", json=ENQ)
    c = admin_client(app, "staff@example.com")
    cid = c.get("/api/admin/enquiries").get_json()["data"]["items"][0]["id"]
    assert c.post(f"/api/admin/conversations/{cid}/reply", json={"body": "  "}).status_code == 422
