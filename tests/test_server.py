# Automated server tests. Run from the project folder:  python -m pytest tests -v
# They use a temporary database, so server/messages.db is not touched.
import os
import sys
import tempfile
import uuid

os.environ["MESSAGING_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import app as server  # noqa: E402


def new_user():
    """Register and log in a new user. Returns (name, logged-in HTTP client)."""
    name = "user_" + uuid.uuid4().hex[:6]
    client = server.app.test_client()
    client.post("/api/register", json={"username": name, "password": "pw"})
    assert client.post("/api/login", json={"username": name, "password": "pw"}).status_code == 200
    return name, client


def send(client, **msg):
    return client.post("/api/messages", json={"client_id": uuid.uuid4().hex, **msg})


def inbox(client, after=0):
    return [m["body"] for m in client.get(f"/api/messages?after={after}").json["messages"]]


def test_login_and_wrong_password():
    name, _ = new_user()
    client = server.app.test_client()
    assert client.post("/api/login", json={"username": name, "password": "wrong"}).status_code == 401
    assert server.db.query("SELECT password_hash FROM users WHERE username = ?", (name,))[0]["password_hash"] != "pw"


def test_special_characters_and_only_recipient_gets_it():
    alice, a = new_user()
    bob, b = new_user()
    carol, c = new_user()
    text = 'مرحبا "quotes" {braces} | \\ \\n \\t typed\nnew line\ttab'
    send(a, to_user=bob, body=text)
    assert inbox(b) == [text]
    assert inbox(c) == []


def test_no_duplicates_and_offline_sync():
    alice, a = new_user()
    bob, b = new_user()
    a.post("/api/messages", json={"client_id": "same", "to_user": bob, "body": "0"})
    a.post("/api/messages", json={"client_id": "same", "to_user": bob, "body": "0"})  # sent twice
    last_id = b.get("/api/messages?after=0").json["messages"][-1]["id"]
    for i in "123":                            # bob is offline now
        send(a, to_user=bob, body=i)
    assert inbox(b) == ["0", "1", "2", "3"]
    assert inbox(b, after=last_id) == ["1", "2", "3"]


def test_socketio_push():
    alice, a = new_user()
    bob, b = new_user()
    bob_socket = server.socketio.test_client(server.app, flask_test_client=b)
    assert bob_socket.is_connected()
    send(a, to_user=bob, body="hello")          # sent with protocol B, received with A
    received = [e for e in bob_socket.get_received() if e["name"] == "message"]
    assert received[0]["args"]["body"] == "hello"
    assert [m["body"] for m in bob_socket.emit("sync", 0, callback=True)] == ["hello"]
    assert not server.socketio.test_client(server.app).is_connected()  # not logged in


def test_group_chat():
    alice, a = new_user()
    bob, b = new_user()
    carol, c = new_user()
    dave, d = new_user()
    group_id = a.post("/api/groups", json={"name": "team", "members": [bob, carol]}).json["group_id"]
    send(a, to_group=group_id, body="hi group")
    assert inbox(b) == inbox(c) == [f"{alice} created the group", "hi group"]
    assert inbox(d) == []                                       # not a member
    assert send(d, to_group=group_id, body="x").status_code == 400
