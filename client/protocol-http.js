// protocol-http.js - PROTOCOL B on the client: plain HTTP + JSON, polling every 0.5 s.
//
// Same interface as protocol-socketio.js (see that file).

const POLL_EVERY_MS = 500;

function createHttpProtocol({ token, getLastId, onMessages, onStatus, onLoggedOut }) {
  const headers = { "Content-Type": "application/json", Authorization: "Bearer " + token };
  let stopped = false;

  // RECEIVE: ask "anything newer than the last id I have?", wait, ask again...
  async function pollLoop() {
    while (!stopped) {
      try {
        const res = await fetch("/api/messages?after=" + getLastId(),
                                { headers, signal: AbortSignal.timeout(5000) });
        if (res.status === 401) return onLoggedOut();
        const data = await res.json();
        onMessages(data.messages);
        onStatus(true);
      } catch (e) {
        onStatus(false); // no network: just try again on the next round
      }
      await new Promise((r) => setTimeout(r, POLL_EVERY_MS));
    }
  }
  pollLoop();

  return {
    // SEND: one POST per message.
    async send(msg) {
      const res = await fetch("/api/messages", {
        method: "POST", headers, body: JSON.stringify(msg), signal: AbortSignal.timeout(5000),
      });
      return res.json(); // {message} or {error}
    },
    stop() { stopped = true; },
  };
}
