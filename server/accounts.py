# log in, list users, create groups ( httppp used for both protocols)
# after login, el username goes in flask's signed session cookie, which the browser sends automatically with every HTTP request and Socket.IO connection.


from flask import Blueprint, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import database as db
from chat import send_message

accounts = Blueprint("accounts", __name__)


@accounts.post("/api/register")
def register():
    name, password = request.json.get("username", "").strip(), request.json.get("password", "")
    if not name or not password:
        return {"error": "Username and password are required."}, 400
    if db.query("SELECT 1 FROM users WHERE username = ?", (name,)):
        return {"error": "Username already taken."}, 400
    # Only a salted hash of the password is stored, never the password itself.
    db.query("INSERT INTO users VALUES (?, ?)", (name, generate_password_hash(password)))
    return {"ok": True}


@accounts.post("/api/login")
def login():
    name, password = request.json.get("username", "").strip(), request.json.get("password", "")
    user = db.query("SELECT * FROM users WHERE username = ?", (name,))
    if not user or not check_password_hash(user[0]["password_hash"], password):
        return {"error": "Wrong username or password."}, 401
    session["user"] = name
    session.permanent = True  # stay logged in after closing the browser
    return {"ok": True}


@accounts.post("/api/logout")
def logout():
    session.clear()
    return {"ok": True}


@accounts.get("/api/users")
def users():
    """Who am I, who else is registered, and which groups am I in."""
    me = session.get("user")
    if not me:
        return {"error": "Not logged in."}, 401
    groups = db.query("SELECT g.* FROM groups g JOIN group_members m ON m.group_id = g.id "
                      "WHERE m.username = ?", (me,))
    all_users = [r["username"] for r in db.query("SELECT username FROM users ORDER BY username")]
    return {"me": me, "users": all_users, "groups": groups}


@accounts.post("/api/groups")
def create_group():
    me = session.get("user")
    if not me:
        return {"error": "Not logged in."}, 401
    members = set(request.json.get("members", [])) | {me}
    known = {r["username"] for r in db.query("SELECT username FROM users")}
    if len(members) < 3 or not members <= known:
        return {"error": "A group needs at least 3 registered users (you included)."}, 400

    db.query("INSERT INTO groups (name) VALUES (?)", (request.json.get("name", "Group"),))
    group_id = db.query("SELECT MAX(id) AS id FROM groups")[0]["id"]
    for m in members:
        db.query("INSERT INTO group_members VALUES (?, ?)", (group_id, m))
    # A first message tells all members (even offline ones, later) that the group exists.
    send_message(me, {"to_group": group_id, "body": f"{me} created the group",
                      "client_id": f"new-group-{group_id}"})
    return {"group_id": group_id}
