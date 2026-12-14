"""
Automated tests for the server. Run from the project folder with:

    python -m pytest tests -v

They use a temporary database, so your real messages.db is not touched.
"""

import os
import sys
import tempfile
import uuid

# Use a throw-away database and make the server/ folder importable.
os.environ["MESSAGING_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

import app as server  # noqa: E402
import database  # noqa: E402

http = server.app.test_client()


def new_user():
    """Register + log in a fresh user. Returns (username, token)."""
    name = "user_" + uuid.uuid4().hex[:6]
    assert http.post("/api/register", json={"username": name, "password": "pw"}).status_code == 200
    token = http.post("/api/login", json={"username": name, "password": "pw"}).json["token"]
    return name, token


def auth(token):
    return {"Authorization": "Bearer " + token}


def http_send(token, **msg):
    msg.setdefault("client_id", uuid.uuid4().hex)
    return http.post("/api/messages", json=msg, headers=auth(token))


def http_poll(token, after=0):
    return http.get(f"/api/messages?after={after}", headers=auth(token)).json["messages"]


# --------------------------------------------------------------- accounts

def test_wrong_password_is_rejected_and_password_is_hashed():
    name, _ = new_user()
    assert http.post("/api/login", json={"username": name, "password": "nope"}).status_code == 401
    assert database.get_password_hash(name) != "pw"


def test_username_must_be_unique():
    name, _ = new_user()
    r = http.post("/api/register", json={"username": name, "password": "x"})
    assert r.status_code == 400


# --------------------------------------------------------------- protocol B (HTTP)

def test_special_characters_arrive_exactly_as_typed():
    alice, ta = new_user()
    bob, tb = new_user()
    text = 'مرحبا "quotes" {braces} | pipe \\ backslash \\n \\t literal\nreal new line\ttab'
    http_send(ta, to_user=bob, body=text)
    assert http_poll(tb)[-1]["body"] == text


def test_resent_message_is_stored_once():
    alice, ta = new_user()
    bob, tb = new_user()
    http_send(ta, to_user=bob, body="hi", client_id="same-id")
    http_send(ta, to_user=bob, body="hi", client_id="same-id")
    assert len(http_poll(tb)) == 1


def test_offline_user_gets_missed_messages_in_order():
    alice, ta = new_user()
    bob, tb = new_user()
    http_send(ta, to_user=bob, body="0")
    last_seen = http_poll(tb)[-1]["id"]
    for i in range(1, 4):                       # bob is "offline" now
        http_send(ta, to_user=bob, body=str(i))
    missed = http_poll(tb, after=last_seen)     # bob comes back
    assert [m["body"] for m in missed] == ["1", "2", "3"]


def test_message_only_reaches_its_recipient():
    alice, ta = new_user()
    bob, tb = new_user()
    carol, tc = new_user()
    http_send(ta, to_user=bob, body="secret")
    assert http_poll(tc) == []


# --------------------------------------------------------------- protocol A (Socket.IO)

def test_socketio_push_and_cross_protocol():
    alice, ta = new_user()
    bob, tb = new_user()
    bob_socket = server.socketio.test_client(server.app, auth={"token": tb})
    alice_socket = server.socketio.test_client(server.app, auth={"token": ta})
    assert bob_socket.is_connected()

    reply = alice_socket.emit("send", {"to_user": bob, "body": "hello", "client_id": "c1"},
                              callback=True)
    assert reply["message"]["body"] == "hello"
    pushed = [e for e in bob_socket.get_received() if e["name"] == "message"]
    assert pushed[0]["args"]["body"] == "hello"

    # an HTTP (protocol B) user's message is pushed to a Socket.IO user too
    http_send(ta, to_user=bob, body="from http")
    pushed = [e for e in bob_socket.get_received() if e["name"] == "message"]
    assert pushed[0]["args"]["body"] == "from http"

    # sync returns the history
    history = bob_socket.emit("sync", {"after": 0}, callback=True)
    assert [m["body"] for m in history] == ["hello", "from http"]


def test_socketio_refuses_bad_token():
    client = server.socketio.test_client(server.app, auth={"token": "wrong"})
    assert not client.is_connected()


# --------------------------------------------------------------- groups

def test_group_message_reaches_all_members_only():
    alice, ta = new_user()
    bob, tb = new_user()
    carol, tc = new_user()
    dave, td = new_user()
    r = http.post("/api/groups", json={"name": "team", "members": [bob, carol]}, headers=auth(ta))
    group_id = r.json["group"]["id"]
    http_send(ta, to_group=group_id, body="hello group")

    for token in (tb, tc):
        bodies = [m["body"] for m in http_poll(token) if m["to_group"] == group_id]
        assert "hello group" in bodies
    assert http_poll(td) == []                  # not a member
    # dave can't post into the group either
    assert http_send(td, to_group=group_id, body="x").status_code == 400


def test_group_needs_three_members():
    alice, ta = new_user()
    bob, tb = new_user()
    r = http.post("/api/groups", json={"name": "small", "members": [bob]}, headers=auth(ta))
    assert r.status_code == 400


# --------------------------------------------------------------- persistence

def test_messages_survive_restart():
    alice, ta = new_user()
    bob, tb = new_user()
    http_send(ta, to_user=bob, body="keep me")
    database.init_db()                          # what happens when the server starts again
    assert database.messages_for(bob, 0)[-1]["body"] == "keep me"
