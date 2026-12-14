"""
chat.py - The chat rules, shared by BOTH application-layer protocols.

Nothing in here knows about HTTP or Socket.IO. The two protocol files
(protocol_http.py and protocol_socketio.py) only translate their own
message format into calls to these functions.
"""

import secrets

from werkzeug.security import check_password_hash, generate_password_hash

import database
import metrics

# Functions to call whenever a NEW message is stored.
# protocol_socketio.py adds a function here that pushes the message to
# connected sockets. (HTTP clients don't need it: they poll.)
new_message_listeners = []


# ---------------------------------------------------------------- accounts

def register(username, password):
    """Returns an error string, or None on success."""
    username = (username or "").strip()
    if not username or not password:
        return "Username and password are required."
    if len(username) > 30:
        return "Username is too long."
    # Passwords are never stored in plain text, only a salted hash.
    if not database.create_user(username, generate_password_hash(password)):
        return "Username already taken."
    return None


def login(username, password):
    """Returns a session token, or None if the username/password is wrong."""
    username = (username or "").strip()
    stored_hash = database.get_password_hash(username)
    if stored_hash is None or not check_password_hash(stored_hash, password or ""):
        return None
    token = secrets.token_hex(16)  # random, unguessable
    database.save_session(token, username)
    return token


def user_for_token(token):
    return database.user_for_token(token) if token else None


# ---------------------------------------------------------------- groups

def create_group(creator, name, members):
    """Returns (group, error)."""
    name = (name or "").strip()
    all_users = set(database.list_users())
    members = sorted(set(members or []) | {creator})
    if not name:
        return None, "Group name is required."
    if len(members) < 3:
        return None, "A group needs at least 3 members (including you)."
    unknown = [m for m in members if m not in all_users]
    if unknown:
        return None, "Unknown users: " + ", ".join(unknown)

    group_id = database.create_group(name, members)
    # A first "system" message tells every member that the group exists.
    # It travels through the normal message path, so offline members
    # get it too when they come back.
    send_message(creator, {"to_group": group_id,
                           "body": f"{creator} created the group",
                           "client_id": f"group-created-{group_id}"})
    return {"id": group_id, "name": name, "members": members}, None


# ---------------------------------------------------------------- messages

def send_message(sender, data):
    """
    Validate and store a message sent by `sender`.
    data = {"to_user": "bob"} or {"to_group": 3}, plus "body" and "client_id".
    Returns (message, error).
    """
    body = data.get("body")
    client_id = str(data.get("client_id") or "")
    to_user = data.get("to_user")
    to_group = data.get("to_group")

    # The body is kept EXACTLY as typed (no strip), so \n, \t, quotes and
    # Arabic text arrive unchanged.
    if not isinstance(body, str) or not body.strip():
        return None, "Message is empty."
    if not client_id:
        return None, "client_id is required."
    if to_group is not None:
        if sender not in database.group_members(to_group):
            return None, "You are not a member of this group."
        to_user = None
    elif to_user not in database.list_users():
        return None, "Unknown recipient."

    message, is_new = database.save_message(sender, to_user, to_group, body, client_id)

    if is_new:
        metrics.count_message(body)
        for listener in new_message_listeners:
            listener(message)
    # If it is NOT new, the client re-sent a message we already have
    # (e.g. the first reply was lost). We just confirm it again.
    return message, None


def recipients_of(message):
    """Every username that should see this message (sender included)."""
    if message["to_group"] is not None:
        return database.group_members(message["to_group"])
    return list({message["sender"], message["to_user"]})


def messages_for(username, after_id):
    return database.messages_for(username, after_id)
