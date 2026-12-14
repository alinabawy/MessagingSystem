"""
metrics.py - Live server statistics for monitoring and debugging.

Shown on http://<server>:5000/metrics (the page refreshes itself every second).
  - active connections (Socket.IO sockets + HTTP clients that polled recently)
  - messages per second and bytes per second (over the last 5 seconds)
  - total messages since the server started
"""

import threading
import time
from collections import deque

WINDOW = 5           # seconds used to compute the "per second" rates
HTTP_TIMEOUT = 5     # an HTTP client counts as active if it polled in the last 5 s

_lock = threading.Lock()
_socket_clients = {}      # socket id -> username
_http_clients = {}        # session token -> (username, last poll time)
_recent = deque()         # (time, size in bytes) of recent messages
_total_messages = 0
_started = time.time()


def socket_connected(sid, username):
    with _lock:
        _socket_clients[sid] = username


def socket_disconnected(sid):
    with _lock:
        _socket_clients.pop(sid, None)


def http_seen(token, username):
    with _lock:
        _http_clients[token] = (username, time.time())


def count_message(body):
    global _total_messages
    with _lock:
        _recent.append((time.time(), len(body.encode("utf-8"))))
        _total_messages += 1


def snapshot():
    """Everything the metrics page shows, as a dict."""
    now = time.time()
    with _lock:
        while _recent and _recent[0][0] < now - WINDOW:
            _recent.popleft()
        http_active = {t: u for t, (u, seen) in _http_clients.items()
                       if now - seen < HTTP_TIMEOUT}
        online = sorted(set(_socket_clients.values()) | set(http_active.values()))
        return {
            "socket_connections": len(_socket_clients),
            "http_connections": len(http_active),
            "active_connections": len(_socket_clients) + len(http_active),
            "online_users": online,
            "messages_per_sec": round(len(_recent) / WINDOW, 2),
            "bytes_per_sec": round(sum(size for _, size in _recent) / WINDOW, 1),
            "total_messages": _total_messages,
            "uptime_sec": int(now - _started),
        }
