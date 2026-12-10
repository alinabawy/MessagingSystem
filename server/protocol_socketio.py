from flask import request, session
from flask_socketio import join_room

import database as db
from chat import send_message, socketio, stats


@socketio.on("connect")
def connect():
    if "user" not in session:
        return False  # refuse: not logged in
    join_room(session["user"])  # a user's room holds all their devices
    stats["sockets"][request.sid] = session["user"]
    print("connected:", session["user"])


@socketio.on("disconnect")
def disconnect(reason=None):
    # Runs when a tab closes or a phone stops answering pings. Only this
    # socket is removed; all other connections keep working.
    print("disconnected:", stats["sockets"].pop(request.sid, None))


@socketio.on("sync")
def sync(after):
    return db.messages_for(session["user"], int(after))


@socketio.on("send")
def send(data):
    message, error = send_message(session["user"], data)
    return {"error": error} if error else {"message": message}
