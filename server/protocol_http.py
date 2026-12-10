import time

from flask import Blueprint, request, session

import database as db
from chat import send_message, stats

http_protocol = Blueprint("http_protocol", __name__)


@http_protocol.get("/api/messages")
def receive():
    me = session.get("user")
    if not me:
        return {"error": "Not logged in."}, 401
    stats["http_seen"][me] = time.time()  # counts as an active connection for 5 s
    return {"messages": db.messages_for(me, request.args.get("after", 0, type=int))}


@http_protocol.post("/api/messages")
def send():
    me = session.get("user")
    if not me:
        return {"error": "Not logged in."}, 401
    message, error = send_message(me, request.json)
    return ({"error": error}, 400) if error else {"message": message}
