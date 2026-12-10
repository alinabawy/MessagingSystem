# measuring the 3 performance speeds

import random
import statistics
import sys
import threading
import time
import uuid

import requests
import socketio

SERVER = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"


class User:
    """A test user. protocol "A" = Socket.IO, "B" = HTTP polling every 0.5 s."""

    def __init__(self, protocol="A"):
        self.name = "bench_" + uuid.uuid4().hex[:6]
        self.http = requests.Session()
        self.http.post(SERVER + "/api/register", json={"username": self.name, "password": "pw"})
        self.http.post(SERVER + "/api/login", json={"username": self.name, "password": "pw"})
        self.arrived = {}  # message body -> time it arrived
        if protocol == "A":
            self.sio = socketio.Client()
            self.sio.on("message", lambda m: self.arrived.setdefault(m["body"], time.perf_counter()))
            cookie = "; ".join(f"{k}={v}" for k, v in self.http.cookies.items())
            self.sio.connect(SERVER, headers={"Cookie": cookie}, transports=["websocket"])
        else:
            threading.Thread(target=self.poll, daemon=True).start()

    def poll(self):
        last_id = 0
        while True:
            for m in self.http.get(f"{SERVER}/api/messages?after={last_id}").json()["messages"]:
                self.arrived.setdefault(m["body"], time.perf_counter())
                last_id = m["id"]
            time.sleep(0.5)

    def send(self, body, **to):
        self.http.post(SERVER + "/api/messages", json={"client_id": uuid.uuid4().hex, "body": body, **to})


def measure(sender, receivers, samples=30, **to):
    """Send `samples` messages; return the delay in ms until ALL receivers had each one."""
    delays = []
    for i in range(samples):
        body = f"{i} {uuid.uuid4().hex}"
        start = time.perf_counter()
        sender.send(body, **to)
        while not all(body in r.arrived for r in receivers):
            if time.perf_counter() - start > 5:
                break  # counted as lost
            time.sleep(0.001)
        else:
            delays.append((max(r.arrived[body] for r in receivers) - start) * 1000)
        time.sleep(random.uniform(0.05, 0.6))  # random gap so sends don't line up with polls
    return delays, samples


def row(label, result):
    delays, samples = result
    print(f"| {label} | {statistics.mean(delays):.1f} | {statistics.median(delays):.1f} | "
          f"{max(delays):.1f} | {samples - len(delays)}/{samples} |")


print("\nMetric 1: protocol A vs B, 1 sender -> 1 receiver\n")
print("| Protocol | Avg ms | Median ms | Max ms | Lost |\n|---|---|---|---|---|")
for p in "AB":
    a, b = User(p), User(p)
    row("A: Socket.IO" if p == "A" else "B: HTTP polling", measure(a, [b], to_user=b.name))

print("\nMetric 2: scalability, N Socket.IO clients chatting in pairs at the same time\n")
print("| Clients | Avg ms | Median ms | Max ms | Lost |\n|---|---|---|---|---|")
for n in (2, 10, 20, 50):
    users = [User() for _ in range(n)]
    results = []
    threads = [threading.Thread(target=lambda s=s, r=r: results.append(measure(s, [r], 10, to_user=r.name)))
               for s, r in zip(users[0::2], users[1::2])]
    [t.start() for t in threads]
    [t.join() for t in threads]
    row(n, ([d for ds, _ in results for d in ds], 5 * n))

print("\nMetric 3: group chat, time until the LAST member has the message\n")
print("| Group size | Avg ms | Median ms | Max ms | Lost |\n|---|---|---|---|---|")
a, b = User(), User()
row("2 (one-to-one)", measure(a, [b], to_user=b.name))
for size in (3, 5, 10):
    users = [User() for _ in range(size)]
    group = users[0].http.post(SERVER + "/api/groups", json={"name": "bench", "members": [u.name for u in users]})
    row(size, measure(users[0], users[1:], to_group=group.json()["group_id"]))
