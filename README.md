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
  - database.py            SQLite storage
  - protocol_socketio.py   protocol A: Socket.IO events
  - protocol_http.py       protocol B: HTTP polling
  - accounts.py            register, log in, users, groups
  - (to be added:)
  - app.py                 starts everything (run this file) + metrics numbers
  - chat.py                shared by both protocols: send_message(), live stats
- client/                  the web app the phones open
  - protocols.js           protocol A and B on the phone side
  - (to be added:)
  - index.html, style.css  the page
  - app.js                 chat screen, outbox, no-duplicates logic
  - metrics.html           live metrics page
  - vendor/                Socket.IO browser library (works without internet)
- tests/test_server.py     automated tests
- tools/benchmark.py       measures the performance numbers in the report

## How to run:

You need Python 3.10 or newer on the laptop.

### 1. one-time setup (inside the project folder):
python -m venv .venv
--> Windows:      .venv\Scripts\activate
--> macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt

### 2. start the server:
python server/app.py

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
