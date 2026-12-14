# app.py - starts the server (run this file) and provides the live metrics.
import logging
import os
import socket
import time
from datetime import timedelta

from flask import Flask

import database as db
import protocol_socketio  # noqa: F401 - importing it registers protocol A's events
from accounts import accounts
from chat import socketio, stats
from protocol_http import http_protocol

CLIENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "client")
PORT = 5000
WINDOW = 5  # seconds: rates are averaged over this long

# Every file in client/ is served as-is, e.g. /style.css
app = Flask(__name__, static_folder=CLIENT_DIR, static_url_path="")
app.config["SECRET_KEY"] = "messaging-system-secret"  # signs the login cookie
app.permanent_session_lifetime = timedelta(days=7)

app.register_blueprint(accounts)       # register, log in, groups
app.register_blueprint(http_protocol)  # protocol B
socketio.init_app(app)                 # protocol A


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/metrics")
def metrics_page():
    return app.send_static_file("metrics.html")


@app.get("/api/metrics")
def metrics():
    now = time.time()
    sockets = len(stats["sockets"])  # open Socket.IO connections
    # HTTP has no open connection, so count users who polled in the last 5 s.
    pollers = sum(1 for seen in list(stats["http_seen"].values()) if now - seen < WINDOW)
    total = db.query("SELECT COUNT(*) AS n FROM messages")[0]["n"]
    # CAST AS BLOB makes LENGTH count bytes instead of characters.
    recent = db.query("SELECT COUNT(*) AS n, COALESCE(SUM(LENGTH(CAST(body AS BLOB))), 0) AS size "
                      "FROM messages WHERE created_at > ?", (now - WINDOW,))[0]
    return {
        "socketio": sockets,
        "http": pollers,
        "connections": sockets + pollers,
        "messages_per_s": recent["n"] / WINDOW,
        "bytes_per_s": recent["size"] / WINDOW,
        "total_messages": total,
    }


def lan_ip():
    """The laptop's address on the Wi-Fi, which the phones type in."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # sends nothing, only picks the network card
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


if __name__ == "__main__":
    db.create_tables()
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # don't print every poll
    print(f"Chat:    http://{lan_ip()}:{PORT}")
    print(f"Metrics: http://{lan_ip()}:{PORT}/metrics")
    # 0.0.0.0 = accept connections from other devices, not only this laptop
    socketio.run(app, host="0.0.0.0", port=PORT, allow_unsafe_werkzeug=True)
