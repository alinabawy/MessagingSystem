// protocol-socketio.js - PROTOCOL A on the client: Socket.IO (WebSocket, server pushes).
//
// Both protocol files give app.js the same small interface:
//   const p = createSocketIOProtocol({ token, getLastId, onMessages, onStatus, onLoggedOut });
//   p.send(msg)  -> Promise resolving to {message} or {error}; rejects if offline.

function createSocketIOProtocol({ token, getLastId, onMessages, onStatus, onLoggedOut }) {
  // Same address the page came from, so no phone needs any configuration.
  // reconnectionDelayMax: try again at least every 2 s after losing the network.
  const socket = io({ auth: { token }, reconnectionDelayMax: 2000 });

  socket.on("connect", () => {
    // Ask for everything we missed while offline (or everything, on first load).
    socket.emit("sync", { after: getLastId() }, (messages) => onMessages(messages));
    onStatus(true);
  });

  socket.on("disconnect", () => onStatus(false));

  socket.on("connect_error", (err) => {
    if (err.message === "Not logged in.") onLoggedOut();
  });

  // The server pushes each new message the moment it is stored.
  socket.on("message", (message) => onMessages([message]));

  return {
    send(msg) {
      if (!socket.connected) return Promise.reject(new Error("offline"));
      return new Promise((resolve, reject) => {
        // wait at most 5 s for the server's ack
        socket.timeout(5000).emit("send", msg, (err, reply) => (err ? reject(err) : resolve(reply)));
      });
    },
    stop() { socket.disconnect(); },
  };
}
