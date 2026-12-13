// app.js - The chat screen. Works the same with both protocols.
//  - Every message from the server has a unique, increasing "id". We keep them in a Map
//    by id, so the same message can never be shown twice.
//  - lastId is the highest id we have; after being offline we ask for everything after it.
//  - Messages we send wait in the outbox (shown faded) until the server confirms them.
//    Each has a random client_id, so if we send it again the server stores it only once.

const $ = (id) => document.getElementById(id);
let me, users = [], groups = [], openChat = null, protocol;
const messages = new Map();
let lastId = 0;
const outbox = [];

async function post(url, data) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  return res.json();
}

// ---------- login ----------
async function login(register) {
  const user = { username: $("username").value, password: $("password").value };
  const result = register ? await post("/api/register", user) : {};
  const result2 = result.error ? result : await post("/api/login", user);
  if (result2.error) return ($("login-error").textContent = result2.error);
  localStorage.setItem("protocol", $("protocol").value);
  start();
}

async function logout() {
  await post("/api/logout", {});
  location.reload();
}

// ---------- start (runs on page load too: the login cookie keeps us logged in) ----------
async function start() {
  if (!(await loadUsers())) return; // not logged in: stay on the login screen
  $("login-screen").hidden = true;
  $("chat-screen").hidden = false;
  const useHttp = localStorage.getItem("protocol") === "http";
  $("protocol-name").textContent = useHttp ? "HTTP" : "Socket.IO";
  protocol = useHttp ? httpProtocol(addMessages, setOnline) : socketIOProtocol(addMessages, setOnline);
  setInterval(loadUsers, 10000);   // notice new users
  setInterval(sendOutbox, 2000);   // keep retrying unsent messages
}

async function loadUsers() {
  try {
    const res = await fetch("/api/users");
    if (!res.ok) return false;
    ({ me, users, groups } = await res.json());
    render();
    return true;
  } catch (e) { return false; }
}

function setOnline(online) {
  $("status").textContent = online ? "online" : "offline";
  $("status").className = online ? "online" : "offline";
  if (online) sendOutbox();
}

// ---------- receiving ----------
function addMessages(list) {
  for (const m of list) {
    messages.set(m.id, m);                       // same id twice = stored once
    lastId = Math.max(lastId, m.id);
    if (m.to_group && !groups.some((g) => g.id === m.to_group)) loadUsers(); // added to a new group
  }
  render();
}

// ---------- sending ----------
function send() {
  const body = $("message-input").value;
  if (!body.trim() || !openChat) return;
  const msg = { client_id: Date.now() + "-" + Math.random(), body };
  if (openChat.startsWith("group:")) msg.to_group = Number(openChat.slice(6));
  else msg.to_user = openChat.slice(5);
  outbox.push(msg);
  $("message-input").value = "";
  sendOutbox();
}

let sending = false;
async function sendOutbox() {
  if (sending) return;
  sending = true;
  while (outbox.length) {
    try {
      const reply = await protocol.send(outbox[0]);
      if (reply.error) alert(reply.error); else addMessages([reply.message]);
      outbox.shift();                          // the server answered: done with it
    } catch (e) { break; }                     // offline: try again later
  }
  sending = false;
  render();
}

// ---------- screen ----------
// Which chat a message belongs to: "group:<id>" or "user:<the other person>"
function chatOf(m) {
  if (m.to_group) return "group:" + m.to_group;
  return "user:" + (m.sender === me ? m.to_user : m.sender);
}

function render() {
  // left side: groups and people
  $("chat-list").innerHTML = "";
  const chats = [...groups.map((g) => ["group:" + g.id, "👥 " + g.name]),
                 ...users.filter((u) => u !== me).map((u) => ["user:" + u, u])];
  for (const [key, name] of chats) {
    const li = document.createElement("li");
    li.textContent = name;
    li.className = key === openChat ? "active" : "";
    li.onclick = () => { openChat = key; $("title").textContent = name; $("chat-screen").classList.add("in-chat"); render(); };
    $("chat-list").appendChild(li);
  }

  // right side: messages of the open chat, then our unconfirmed ones
  $("messages").innerHTML = "";
  if (!openChat) return;
  const shown = [...messages.values()].filter((m) => chatOf(m) === openChat).sort((a, b) => a.id - b.id);
  const pending = outbox.filter((m) => chatOf({ ...m, sender: me }) === openChat);
  for (const m of [...shown, ...pending]) {
    const div = document.createElement("div");
    div.className = "msg" + (m.sender === me || !m.id ? " mine" : "") + (m.id ? "" : " pending");
    const time = m.id ? new Date(m.created_at * 1000).toLocaleTimeString() : "sending…";
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = (m.sender || me) + " · " + time;
    div.append(meta, m.body); // added as text, never as HTML, so it shows exactly as typed
    $("messages").appendChild(div);
  }
  $("messages").scrollTop = $("messages").scrollHeight;
}

async function newGroup() {
  const name = prompt("Group name:");
  const members = prompt("Members, separated by commas (at least 2 others):\n" + users.filter((u) => u !== me).join(", "));
  if (!name || !members) return;
  const result = await post("/api/groups", { name, members: members.split(",").map((s) => s.trim()) });
  if (result.error) alert(result.error); else loadUsers();
}

$("login-btn").onclick = () => login(false);
$("register-btn").onclick = () => login(true);
$("logout-btn").onclick = logout;
$("send-btn").onclick = send;
$("new-group-btn").onclick = newGroup;
$("back-btn").onclick = () => { openChat = null; $("title").textContent = "Chats"; $("chat-screen").classList.remove("in-chat"); render(); };
$("protocol").value = localStorage.getItem("protocol") || "socketio";
start();
