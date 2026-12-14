# chat.py - Things both protocols share: the Flask app, the Socket.IO server,
# the live statistics and the function that stores + delivers a message.
import sqlite3
import time

from flask import Flask
from flask_socketio import SocketIO

import database as db

app = Flask(__name__, static_folder="../client", static_url_path="")
app.secret_key = "csen503-messaging"  # signs the login cookie

# Ping every 5 s and give up after 5 s more, so a phone in airplane mode
# is noticed (and counted as disconnected) within about 10 seconds.
socketio = SocketIO(app, ping_interval=5, ping_timeout=5)

# Live statistics shown on /metrics
stats = {
    "sockets": {},     # socket id -> username (protocol A connections)
    "http_seen": {},   # username -> last time it polled (protocol B)
    "recent": [],      # (time, size in bytes) of each message
    "total": 0,
}


def send_message(sender, data):
    """Check, store and deliver one message. Returns (message, error)."""
    body = data.get("body", "")      # kept exactly as typed (no strip)
    to_user = data.get("to_user")
    to_group = data.get("to_group")

    if not isinstance(body, str) or not body.strip():
        return None, "Message is empty."
    if to_group:
        members = db.group_members(to_group)
        if sender not in members:
            return None, "You are not in this group."
        to_user = None
    elif db.query("SELECT 1 FROM users WHERE username = ?", (to_user,)):
        members = [sender, to_user]
    else:
        return None, "Unknown user."

    try:
        db.query("INSERT INTO messages (sender, to_user, to_group, body, client_id, created_at) "
                 "VALUES (?, ?, ?, ?, ?, ?)", (sender, to_user, to_group, body, data["client_id"], time.time()))
        is_new = True
    except sqlite3.IntegrityError:
        is_new = False  # the client sent the same message again: don't store or deliver it twice
    message = db.query("SELECT * FROM messages WHERE sender = ? AND client_id = ?",
                       (sender, data["client_id"]))[0]

    if is_new:
        stats["recent"].append((time.time(), len(body.encode())))
        stats["total"] += 1
        # Push to every Socket.IO client of every recipient (each user has a room
        # named after them). HTTP clients get it on their next poll.
        for username in set(members):
            socketio.emit("message", message, to=username)
    return message, None
