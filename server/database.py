# database.py - SQLite storage. Users, groups and messages survive a server restart.
import os # builds the file path.
import sqlite3 # python's built-in SQLite database
import threading # gives us a lock.

DB_FILE = os.environ.get("MESSAGING_DB", os.path.join(os.path.dirname(__file__), "messages.db"))
lock = threading.Lock()  # only one thread writes to the file at a time //SQLite allows only one writer at a time, so the lock makes threads take turns and stops "database is locked" errors.


def query(sql, args=()):
    """Run any SQL. Returns the rows as a list of dicts (empty for INSERT)."""
    with lock:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        try:
            rows = [dict(r) for r in conn.execute(sql, args).fetchall()]
            conn.commit()
            return rows
        finally:
            conn.close()


def create_tables():
    for sql in [
        "CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password_hash TEXT)",
        "CREATE TABLE IF NOT EXISTS groups (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT)",
        "CREATE TABLE IF NOT EXISTS group_members (group_id INTEGER, username TEXT)",
        # id: increases by 1 for every message. Clients ask for "everything after id N".
        # (sender, client_id) is unique, so a message that is sent twice is stored once.
        """CREATE TABLE IF NOT EXISTS messages (
               id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT, to_user TEXT, to_group INTEGER,
               body TEXT, client_id TEXT, created_at REAL, UNIQUE (sender, client_id))""",
    ]:
        query(sql)


def group_members(group_id):
    return [r["username"] for r in query("SELECT username FROM group_members WHERE group_id = ?", (group_id,))]


def messages_for(username, after_id):
    """Every message this user is allowed to see with id > after_id, oldest first."""
    return query("""SELECT * FROM messages WHERE id > ? AND (sender = ? OR to_user = ?
                    OR to_group IN (SELECT group_id FROM group_members WHERE username = ?))
                    ORDER BY id""", (after_id, username, username, username))
