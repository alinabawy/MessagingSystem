# Automated server tests. Run from the project folder: python -m pytest tests -v
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

import database as db
from app import app, socketio


@pytest.fixture(autouse=True)
def temp_database(tmp_path, monkeypatch):
    """Every test gets its own empty database, so real messages are never touched."""
    monkeypatch.setattr(db, "DB_FILE", str(tmp_path / "test.db"))
    db.create_tables()


def user(name):
    """Register and log in a user; returns a client that keeps the login cookie."""
    client = app.test_client()
    login = {"username": name, "password": "pw"}
    client.post("/api/register", json=login)
    assert client.post("/api/login", json=login).status_code == 200
    return client


def send(client, client_id="c1", body="hello", **to):
    return client.post("/api/messages", json={"client_id": client_id, "body": body, **to})


def inbox(client, after=0):
    return client.get(f"/api/messages?after={after}").get_json()["messages"]


def test_wrong_password_and_taken_name_are_rejected():
    user("ann")
    client = app.test_client()
    assert client.post("/api/login", json={"username": "ann", "password": "no"}).status_code == 401
    assert client.post("/api/register", json={"username": "ann", "password": "x"}).status_code == 400


def test_login_is_required():
    assert app.test_client().get("/api/messages").status_code == 401


def test_message_reaches_only_the_recipient():
    ann, bob, cat = user("ann"), user("bob"), user("cat")
    send(ann, to_user="bob")
    assert [m["body"] for m in inbox(bob)] == ["hello"]
    assert inbox(cat) == []


def test_resent_message_is_stored_once():
    ann, bob = user("ann"), user("bob")
    send(ann, to_user="bob")
    send(ann, to_user="bob")
    assert len(inbox(bob)) == 1


def test_offline_user_gets_only_what_was_missed():
    ann, bob = user("ann"), user("bob")
    send(ann, "c1", "first", to_user="bob")
    last_id = inbox(bob)[-1]["id"]
    send(ann, "c2", "second", to_user="bob")
    assert [m["body"] for m in inbox(bob, after=last_id)] == ["second"]


def test_bad_messages_are_rejected():
    ann = user("ann")
    user("bob")
    assert send(ann, body="   ", to_user="bob").status_code == 400
    assert send(ann, to_user="nobody").status_code == 400


def test_group_needs_three_members_and_reaches_all():
    ann, bob, cat, dan = user("ann"), user("bob"), user("cat"), user("dan")
    too_small = ann.post("/api/groups", json={"name": "g", "members": ["bob"]})
    assert too_small.status_code == 400
    group = ann.post("/api/groups", json={"name": "g", "members": ["bob", "cat"]}).get_json()["group_id"]
    send(ann, to_group=group)
    assert inbox(bob)[-1]["body"] == inbox(cat)[-1]["body"] == "hello"
    assert inbox(dan) == []
    assert send(dan, to_group=group).status_code == 400  # not a member


def test_socketio_push_and_closed_connection():
    ann, bob = user("ann"), user("bob")
    ann_socket = socketio.test_client(app, flask_test_client=ann)
    bob_socket = socketio.test_client(app, flask_test_client=bob)
    ann_socket.disconnect()  # one client leaving must not affect the others
    send(user("cat"), to_user="bob")
    pushed = [e for e in bob_socket.get_received() if e["name"] == "message"]
    assert pushed[0]["args"]["body"] == "hello"  # "message" events carry the data directly
    bob_socket.disconnect()
