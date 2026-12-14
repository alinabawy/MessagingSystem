# CSEN503: Real-Time Client-Server Messaging System Project


Prepared by: 
Ali Nabawy, Hamza Mohamed, Kareem Sameh, Youssef Salama.

Prepared for: 
- Eng. Hana Medhat Abdelfattah Aly Sharabash 
- Prof. Amr Mohamed Saber Omar


A real-time chat app. One laptop runs the server; every phone on the same Wi-Fi opens the chat in its browser. Nothing has to be installed on the phones.

**Features:**
- One-to-one chats, with a separate chat log per person
- Two application-layer protocols (the user chooses one on the login screen):
  - **A: Socket.IO** over a WebSocket. The server pushes messages instantly.
  - **B: HTTP + JSON polling.** The client asks for new messages every 0.5 s.
- No message loss, no duplicates, automatic catch-up after being offline
- **Extra feature 1:** user registration and login, with every message stored in SQLite
  (full history on any device, survives a server restart)
- **Extra feature 2:** group chats (3+ members)
- Live server metrics page: active connections, messages/s, bytes/s, total messages


## Folder structure

- server/                  the Python server
  - database.py            SQLite storage. creates the four tables (users, groups, group_members, messages)
  - protocol_socketio.py   protocol A: Socket.IO events
  - protocol_http.py       protocol B: HTTP polling
  - accounts.py            register, log in, users, groups
  - app.py                 starts everything (run this file) + metrics numbers
  - chat.py                shared by both protocols: send_message(), live stats
- client/                  the web app the phones open
  - protocols.js           protocol A and B on the phone side
  - index.html, style.css  the page
  - app.js                 chat screen, outbox, no-duplicates logic
  - metrics.html           live metrics page
  - vendor/                Socket.IO browser library (works without internet)
- tests/test_server.py     automated tests
- tools/benchmark.py       measures the performance numbers in the report

## Brief explanation of each file's functionality:

server/
  - database.py
      - The only file that talks to the SQLite database (messages.db); creates the four tables (users, groups, group_members, messages) when the server starts
      - The messages.id column grows by one for every message, which is what lets a client say "give me everything after id N"
      - The rule UNIQUE(sender, client_id) is what stops a re-sent message from being saved twice
      - query() runs SQL behind a lock, so only one thread writes at a time
      - group_members() and messages_for(user, after_id), which returns every message a user is allowed to see (sent by them, sent to them, or sent to one of their groups). It is necessary because it is extra feature 1 (persistent storage): messages and accounts survive a server restart.
  - chat.py
      - Code shared by both protocols: creates the Flask app, the Socket.IO server and the live stats used by /metrics
      - Socket.IO heartbeat (ping every 5 s, timeout 5 s), so a phone that drops off (e.g. airplane mode) is noticed in about 10 s
      - send_message() does the whole send: rejects empty messages, checks the recipient exists or the sender is in the group, saves the message, then pushes it to the "room" of every recipient (a room holds all of a user's devices)
      - A repeated client_id is not stored or delivered again (no duplicates)
      - Because both protocols call the same function, a Protocol A user can chat with a Protocol B user
  - accounts.py
      - Register, log in, log out, list users and create groups over plain HTTP (used with both protocols)
      - Passwords are stored only as salted hashes, never as plain text
      - After login the username is kept in Flask's signed session cookie, sent automatically with every request and Socket.IO connection
      - /api/groups creates a group of 3+ registered users and sends a first "X created the group" message, so offline members learn about it when they reconnect. Extra feature 2 (group chat).
  - protocol_socketio.py
      - Protocol A: Socket.IO over one WebSocket that stays open; the server pushes messages instantly
      - connect: refuses users who are not logged in and joins the user's room; disconnect: removes only that one socket, other clients keep working
      - sync N: replies with every message after id N, so a client catches up after being offline
      - send: stores the message via send_message() and replies with an acknowledgement ({message} or {error})
  - protocol_http.py
      - Protocol B: HTTP + JSON with polling; the server only ever answers requests
      - GET /api/messages?after=N returns every message after id N (the client polls every 0.5 s); also marks the user as connected for the metrics
      - POST /api/messages sends a message through the same send_message() and returns it, or a 400 error
  - app.py
      - The file you run (python server/app.py); plugs in accounts.py, protocol_http.py and protocol_socketio.py and creates the tables
      - Serves the web app (/) and the metrics page (/metrics)
      - /api/stats calculates the live metrics: active connections (per protocol), online users, messages/s and bytes/s over the last 5 s, total messages
      - Prints the laptop's Wi-Fi address and listens on 0.0.0.0:5000 so phones on the same network can connect
  - messages.db (created automatically, not in Git)
      - The SQLite file holding all users, groups and messages; delete it (with the server stopped) to start fresh

client/
  - index.html
      - The single page the phones open: login screen (username, password, choice of Protocol A or B) and chat screen (chat list, messages, text box, online/offline status)
      - Loads socket.io.min.js, then protocols.js, then app.js
  - style.css
      - Chat look: own messages on the right, unsent messages shown faded, pre-wrap keeps new lines and tabs exactly as typed
      - Phone layout under 700 px: shows either the chat list or the open chat, with a back button
  - vendor/socket.io.min.js
      - The Socket.IO browser library (v4.8.1) kept locally, so the demo works on a hotspot with no internet
  - protocols.js
      - The phone side of both protocols, with the same interface so app.js works with either one
      - socketIOProtocol(): on every (re)connect sends sync with lastId to get missed messages; receives pushed messages; sends with an acknowledgement (5 s timeout)
      - httpProtocol(): polls GET /api/messages?after=lastId every 0.5 s and sends with POST; a failed request marks the client offline
  - app.js
      - Login/register, keeps you logged in through the cookie, and draws the chat list and messages
      - No duplicates: messages are kept in a Map by their server id, so the same message is never shown twice
      - No loss: each sent message gets a random client_id and waits in an outbox (shown faded) until the server confirms it; the outbox is retried every 2 s and on reconnect, and the same client_id means the server stores it once
      - Offline sync: lastId remembers the newest message, so after reconnecting the client asks only for what it missed, with no page refresh
      - Shows messages as plain text, so special characters appear exactly as typed; also creates groups
  - metrics.html
      - Live server metrics page (/metrics) that refreshes every second from /api/stats: active connections, online users, messages/s, bytes/s, total messages

tests/
  - test_server.py
      - Automated tests (python -m pytest tests -v) using a temporary database, so messages.db is untouched
      - Checks: wrong password refused and passwords hashed; special characters arrive exactly as typed and only to the recipient; a re-sent message is stored once and an offline user gets exactly the missed messages; a message sent over HTTP is pushed live to a Socket.IO client and not-logged-in sockets are refused; group messages reach members only

tools/
  - benchmark.py
      - Measures the performance numbers in the design document (server must be running)
      - Metric 1: latency of Protocol A vs B; Metric 2: scalability with 2, 10, 20 and 50 clients at once; Metric 3: group chat delivery time for 3, 5 and 10 members vs one-to-one
      - Also counts lost messages


Project root
  - requirements.txt: the Python libraries to install (Flask, Flask-SocketIO, python-socketio client for the benchmark, pytest)
  - README.md: features, folder structure, how to run, connect phones and test
  - .gitignore: keeps .venv, cache files and messages.db out of the repository


## Application-layer protocols

Both protocols use TCP (port 5000) and the same UTF-8 JSON message. The user picks A or B at login; both call the same send_message(), so A and B users can chat.

**Message fields** (example: `{"id": 42, "sender": "alice", "to_user": "bob", "to_group": null, "body": "hi", "client_id": "171-0.42", "created_at": 1734160000.5}`)

| Field | Meaning |
|---|---|
| id | Set by the server, +1 per message. Order, catch-up ("after N") and no duplicates on screen |
| sender | Author, taken from the login cookie |
| to_user / to_group | Recipient username OR group id (the other is null) |
| body | Text exactly as typed |
| client_id | Random id from the sender; a re-send reuses it, so the server stores it once |
| created_at | Server time (Unix seconds) |

**Rules (both):** must be logged in (signed session cookie, otherwise refused / 401) · server replies only after saving, until then the message waits in the outbox and is retried every 2 s or on reconnect (no loss) · after being offline the client asks for every message after its lastId · errors come back as `{"error": "..."}`

### Protocol A: Socket.IO (push)
  - client -> server `sync` lastId -> reply: all messages with id > lastId (sent on every connect/reconnect)
  - client -> server `send` `{client_id, to_user|to_group, body}` -> reply (ack): `{message}` or `{error}`
  - server -> client `message` {message} -> pushed instantly to every device of each recipient (one room per user)
  - Heartbeat every 5 s (5 s timeout): a dead client is dropped within ~10 s, others are not affected

### Protocol B: HTTP + JSON polling (pull)
  - `POST /api/messages` `{client_id, to_user|to_group, body}` -> `200 {message}` / `400 {error}` / `401`
  - `GET /api/messages?after=N` -> `200 {messages: [all with id > N]}`, polled every 0.5 s (this also does the catch-up)
  - A failed request = offline; the client just tries again on the next poll

### Difference

| | A: Socket.IO | B: HTTP polling |
|---|---|---|
| Connection | 1 open WebSocket | New request every 0.5 s |
| Delivery | Server pushes | Client asks |
| Latency (benchmark) | ~9 ms | ~265 ms (max ~0.5 s) |
| Idle cost | Heartbeat every 5 s | 2 requests/s per client |
| Offline detection | Heartbeat (~10 s) | Next failed request |


## Additional functionality

### Extra feature 1: User registration + persistent storage (SQLite)
  - What it does
      - Users register and log in with a username and password
      - All users, groups and messages are saved in SQLite (server/messages.db), so the full chat history appears on any device and survives a server restart
      - Users stay logged in after closing the browser or restarting the server
  - How it works (main design decisions)
      - Passwords are stored only as salted hashes (werkzeug generate_password_hash / check_password_hash), never as plain text
      - After login the username is kept in Flask's signed session cookie; the browser sends it with every HTTP request and with the Socket.IO connection, and it cannot be faked without the server's secret key
      - A message is written to the database before the server confirms it, so a confirmed message is never lost
      - Every message gets an increasing id, so any device can ask for "everything after id N" to load history or catch up after being offline
      - UNIQUE(sender, client_id) means a message re-sent by the client is stored only once
      - Where in the code: server/accounts.py (register, login), server/database.py (tables, messages_for())
  - Known limits
      - Plain HTTP: passwords, cookies and messages are not encrypted on the network
      - The secret key that signs the cookie is written in the code (chat.py)
      - No password reset, no account deletion
      - SQLite allows one writer at a time: fine for a class demo, not for thousands of users

### Extra feature 2: Group chat
  - What it does
      - Any user can create a named group of 3 or more registered users (themselves included)
      - Each group has its own chat log, separate from one-to-one chats; members can be on Protocol A or B
  - How it works (main design decisions)
      - One stored copy per group message (to_group = group id), not one copy per member
      - Who may see a message is decided by the group_members table, both for live delivery and for offline sync (messages_for() includes "to_group IN my groups")
      - Live delivery: the server pushes the message once to the Socket.IO room of each member (a room holds all of that user's devices); HTTP members get it on their next poll
      - Only members can post to a group (send_message() checks membership)
      - Creating a group sends a first "X created the group" message through the normal send path, so offline members learn about the group when they reconnect, exactly once
      - Where in the code: server/accounts.py (create_group), server/chat.py (send_message), server/database.py (group_members, messages_for)
  - Known limits
      - Members cannot be added or removed after the group is created, and no one can leave
      - No group admins
      - Members are typed as comma-separated usernames
      - No read receipts or "typing..." indicators

## Performance evaluation

**Method (all metrics)**
  - Tool: tools/benchmark.py (run with the server running: python tools/benchmark.py)
  - It creates test users and measures latency = time from sending a message until the receiver has it, in milliseconds. Sender and receiver run in the same program, so one clock is used
  - Message size: short text, 34-35 characters (a number plus a random 32-character id), so ~35 bytes of text per message
  - Sending is an HTTP POST; receivers use the protocol being tested (Protocol A = Socket.IO push, Protocol B = HTTP polling every 0.5 s)
  - Random gap of 0.05-0.6 s between messages, so sends don't line up with polls
  - A message not received within 5 s counts as lost
  - Distance: server and all clients on one laptop (loopback, no Wi-Fi). Re-run on the demo laptop, ideally with clients on a second device over Wi-Fi, and replace the numbers

### Metric 1: Protocol comparison (A vs B)
  - Setup: 1 sender -> 1 receiver, one-to-one chat, 30 messages per protocol

| Protocol | Avg ms | Median ms | Max ms | Lost |
|---|---|---|---|---|
| A: Socket.IO | 8.6 | 7.1 | 46.8 | 0/30 |
| B: HTTP polling (0.5 s) | 264.6 | 275.2 | 511.7 | 0/30 |

  - Explanation: A is about 30x faster because the server pushes the message the moment it is stored. In B the message waits for the receiver's next poll, on average half the interval (~250 ms) plus the request time; the worst case is about one full interval (~500 ms). Both lost nothing.

### Metric 2: Scalability (number of clients)
  - Setup: Protocol A, N clients (2, 10, 20, 50) connected at the same time and chatting in pairs simultaneously, 10 messages per pair (5 x N messages per row)

| Clients | Avg ms | Median ms | Max ms | Lost |
|---|---|---|---|---|
| 2 | 12.8 | 8.3 | 40.3 | 0/10 |
| 10 | 10.0 | 8.2 | 37.3 | 0/50 |
| 20 | 10.6 | 8.4 | 33.9 | 0/100 |
| 50 | 15.6 | 8.0 | 106.4 | 0/250 |

  - Explanation: up to 20 clients latency stays flat (~8 ms median), because every connection is handled in its own thread. At 50 the median is unchanged but the average and maximum rise: under bursts, threads queue for the SQLite write lock. No message was lost at any size.

### Metric 3: Additional feature (group size)
  - Setup: Protocol A, one sender, group sizes 3, 5 and 10 compared with a one-to-one chat; latency is the time until the LAST member has the message; 30 messages per row

| Group size | Avg ms | Median ms | Max ms | Lost |
|---|---|---|---|---|
| 2 (one-to-one) | 9.1 | 7.6 | 38.5 | 0/30 |
| 3 | 10.7 | 9.6 | 25.3 | 0/30 |
| 5 | 9.5 | 8.6 | 28.5 | 0/30 |
| 10 | 12.6 | 11.5 | 20.2 | 0/30 |

  - Explanation: delivery time grows only slowly with group size because the server stores one copy and then pushes once per member; a 10-member group costs only ~3-4 ms more than a one-to-one chat.





## How to run:

You need Python 3.10 or newer on the laptop.

### 1. first- time one-time setup (inside the project folder):

1. python -m venv .venv
2. run the appropriate activation command for your device:
  --> Windows:      .venv\Scripts\activate
  --> macOS/Linux:  source .venv/bin/activate
3. pip install -r requirements.txt
4. python server/app.py


### 2. starting the server:

1. run the appropriate activation command for your device:
  --> Windows:      .venv\Scripts\activate
  --> macOS/Linux:  source .venv/bin/activate
2. python server/app.py

The server prints two addresses, for example:                   

  - Chat:    http://192.168.1.5:5000
  - Metrics: http://192.168.1.5:5000/metrics


1. Connect every phone to the **same Wi-Fi or hotspot** as the laptop.
2. On each phone open the **Chat** address, type a username and password, pick a protocol,
  and press **Register** (the first time) or **Log in**.
3. Open the **Metrics** address on the laptop to watch connections and traffic live.
- If a phone can't open the page: allow Python through the laptop's firewall
  (Windows asks the first time; choose "Private networks"), and make sure the hotspot
  doesn't block devices from reaching each other ("client isolation").

## How to test:

python -m pytest tests -v          
  - automated server tests (uses a temporary database)
python tools/benchmark.py          
  - performance numbers (server must be running)

## Resetting the system:

To start with an empty database: stop the server and delete `server/messages.db`.
