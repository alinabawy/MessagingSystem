# app.py - Start the server:  python server/app.py
# Then open the printed address on every phone on the same Wi-Fi.
import socket
import time

import database as db
import protocol_socketio  # noqa: F401  (importing it registers the Socket.IO events)
from accounts import accounts
from chat import app, socketio, stats
from protocol_http import http_protocol

app.register_blueprint(accounts)
app.register_blueprint(http_protocol)
db.create_tables()


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/metrics")
def metrics_page():
    return app.send_static_file("metrics.html")


@app.get("/api/stats")
def live_stats():
    now = time.time()
    stats["recent"] = [m for m in stats["recent"] if now - m[0] < 5]  # keep the last 5 s
    http_users = [u for u, seen in stats["http_seen"].items() if now - seen < 5]
    return {
        "socket_connections": len(stats["sockets"]),
        "http_connections": len(http_users),
        "online_users": sorted(set(stats["sockets"].values()) | set(http_users)),
        "messages_per_sec": len(stats["recent"]) / 5,
        "bytes_per_sec": sum(size for _, size in stats["recent"]) / 5,
        "total_messages": stats["total"],
    }


if __name__ == "__main__":
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))  # sends nothing, just finds this laptop's Wi-Fi address
    ip = s.getsockname()[0]
    print(f"Chat:    http://{ip}:5000\nMetrics: http://{ip}:5000/metrics")
    socketio.run(app, host="0.0.0.0", port=5000, allow_unsafe_werkzeug=True)
