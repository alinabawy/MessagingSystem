// protocols.js - The two ways the web app can talk to the server.
// Both return an object with send(msg), which resolves to {message} or {error}
// and fails if we are offline. New messages are handed to onMessages(list).

// PROTOCOL A: Socket.IO. One connection stays open and the server pushes messages.
function socketIOProtocol(onMessages, onStatus) {
  const socket = io({ reconnectionDelayMax: 2000 }); // reconnect at least every 2 s
  socket.on("connect", () => {
    onStatus(true);
    socket.emit("sync", lastId, onMessages); // get everything we missed while offline
  });
  socket.on("disconnect", () => onStatus(false));
  socket.on("message", (message) => onMessages([message]));
  return {
    send: (msg) => socket.connected ? socket.timeout(5000).emitWithAck("send", msg)
                                    : Promise.reject("offline"),
  };
}

// PROTOCOL B: HTTP polling. Ask "anything after lastId?" every 0.5 s.
function httpProtocol(onMessages, onStatus) {
  async function poll() {
    try {
      const res = await fetch("/api/messages?after=" + lastId, { signal: AbortSignal.timeout(5000) });
      onMessages((await res.json()).messages);
      onStatus(true);
    } catch (e) {
      onStatus(false); // no network: try again next time
    }
    setTimeout(poll, 500);
  }
  poll();
  return {
    send: (msg) => fetch("/api/messages", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(msg), signal: AbortSignal.timeout(5000),
    }).then((res) => res.json()),
  };
}
