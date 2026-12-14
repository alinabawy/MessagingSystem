# chat.py - shared by both protocols: saving and delivering messages, live stats.
import time

from flask_socketio import SocketIO

import database as db

MAX_LENGTH = 2000  # characters per message

socketio = SocketIO()  # app.py attaches it to the Flask app

# Who is connected right now; app.py reads this for the metrics page.
stats = {
    "sockets": {},    # Socket.IO connection id -> username
    "http_seen": {},  # username -> time of their last HTTP poll
}


def send_message(sender, data):
    """Check, store and push one message. Returns (message, error)."""
    if not isinstance(data, dict):
        return None, "Invalid message."
    body, client_id = data.get("body"), data.get("client_id")
    to_user, to_group = data.get("to_user"), data.get("to_group")

    if not isinstance(body, str) or not body.strip() or len(body) > MAX_LENGTH:
        return None, f"A message needs 1 to {MAX_LENGTH} characters."
    if not isinstance(client_id, str) or not client_id:
        return None, "Missing client_id."

    # A message goes to one group or to one user, never both.
    if to_group is not None:
        members = db.group_members(to_group)
        if sender not in members:
            return None, "You are not in this group."
        to_user, receivers = None, members
    else:
        if not db.query("SELECT 1 FROM users WHERE username = ?", (to_user,)):
            return None, "No such user."
        receivers = {sender, to_user}

    # (sender, client_id) is unique, so a resent message is ignored, not stored twice.
    db.query("INSERT OR IGNORE INTO messages (sender, to_user, to_group, body, client_id, created_at) "
             "VALUES (?, ?, ?, ?, ?, ?)", (sender, to_user, to_group, body, client_id, time.time()))
    message = db.query("SELECT * FROM messages WHERE sender = ? AND client_id = ?", (sender, client_id))[0]

    # Push to Socket.IO users (each has a room with their name). HTTP users get it
    # on their next poll, and offline users when they reconnect.
    for username in receivers:
        socketio.emit("message", message, to=username)
    return message, None
