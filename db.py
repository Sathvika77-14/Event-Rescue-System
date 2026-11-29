import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime

DB_PATH = "data/app.db"
PROFILE_FIELDS = ["full_name", "email", "phone", "organization", "location", "bio"]
BOOKING_COLS = ["vendor_name", "category", "phone", "address", "maps_url", "source",
                "item_id", "item_name", "event_time", "guests", "budget", "notes", "message"]


def _conn():
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _now():
    return datetime.now().isoformat(timespec="seconds")


def init_db():
    with closing(_conn()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            salt TEXT NOT NULL,
            pw_hash TEXT NOT NULL,
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY,
            full_name TEXT DEFAULT '', email TEXT DEFAULT '', phone TEXT DEFAULT '',
            organization TEXT DEFAULT '', location TEXT DEFAULT '', bio TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS agendas (
            user_id INTEGER PRIMARY KEY,
            event_name TEXT, city TEXT, event_date TEXT, events_json TEXT,
            share_token TEXT UNIQUE,
            notice TEXT DEFAULT '', notice_at TEXT DEFAULT '',
            updated TEXT
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, created TEXT NOT NULL, level TEXT, text TEXT
        );
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            vendor_name TEXT, category TEXT, phone TEXT, address TEXT, maps_url TEXT,
            source TEXT, item_id TEXT, item_name TEXT, event_time TEXT, guests INTEGER,
            budget TEXT, notes TEXT, message TEXT,
            status TEXT DEFAULT 'Requested', created TEXT
        );
        """)
        c.commit()


# ---------------- users ----------------
def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), 200_000
    ).hex()


def create_user(username, password):
    username = (username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", username):
        return False, "Username must be 3-30 characters: letters, numbers, dot or underscore."
    if len(password or "") < 6:
        return False, "Password must be at least 6 characters."
    salt = secrets.token_hex(16)
    try:
        with closing(_conn()) as c:
            c.execute(
                "INSERT INTO users (username, salt, pw_hash, created) VALUES (?,?,?,?)",
                (username, salt, _hash(password, salt), _now()),
            )
            c.commit()
    except sqlite3.IntegrityError:
        return False, "That username is already taken."
    return True, "Account created. You can now log in."


def verify_user(username, password):
    username = (username or "").strip().lower()
    with closing(_conn()) as c:
        row = c.execute(
            "SELECT id, username, salt, pw_hash FROM users WHERE username=?", (username,)
        ).fetchone()
    if row and hmac.compare_digest(_hash(password or "", row["salt"]), row["pw_hash"]):
        return {"id": row["id"], "username": row["username"]}
    return None


def get_user(user_id):
    with closing(_conn()) as c:
        r = c.execute("SELECT id, username, created FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(r) if r else None


def change_password(user_id, old, new):
    if len(new or "") < 6:
        return False, "New password must be at least 6 characters."
    with closing(_conn()) as c:
        r = c.execute("SELECT salt, pw_hash FROM users WHERE id=?", (user_id,)).fetchone()
        if not r or not hmac.compare_digest(_hash(old or "", r["salt"]), r["pw_hash"]):
            return False, "Current password is incorrect."
        salt = secrets.token_hex(16)
        c.execute("UPDATE users SET salt=?, pw_hash=? WHERE id=?", (salt, _hash(new, salt), user_id))
        c.commit()
    return True, "Password updated."


# ---------------- profile ----------------
def get_profile(user_id):
    with closing(_conn()) as c:
        r = c.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,)).fetchone()
    data = {f: "" for f in PROFILE_FIELDS}
    if r:
        data.update({f: r[f] or "" for f in PROFILE_FIELDS})
    return data


def save_profile(user_id, data):
    vals = [str(data.get(f, "")).strip() for f in PROFILE_FIELDS]
    with closing(_conn()) as c:
        c.execute(
            "INSERT OR REPLACE INTO profiles (user_id, full_name, email, phone, organization, "
            "location, bio) VALUES (?,?,?,?,?,?,?)",
            (user_id, *vals),
        )
        c.commit()


# ---------------- agenda ----------------
def _agenda_row(r):
    if not r:
        return None
    return {
        "event_name": r["event_name"] or "", "city": r["city"] or "",
        "event_date": r["event_date"] or "", "events": json.loads(r["events_json"] or "[]"),
        "share_token": r["share_token"], "notice": r["notice"] or "",
        "notice_at": r["notice_at"] or "", "updated": r["updated"] or "",
    }


def save_agenda(user_id, event_name, city, events, event_date=""):
    with closing(_conn()) as c:
        c.execute(
            """INSERT INTO agendas (user_id, event_name, city, event_date, events_json, share_token, updated)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(user_id) DO UPDATE SET
                 event_name=excluded.event_name, city=excluded.city,
                 event_date=excluded.event_date, events_json=excluded.events_json,
                 updated=excluded.updated""",
            (user_id, event_name, city, event_date, json.dumps(events),
             secrets.token_urlsafe(8), _now()),
        )
        c.commit()


def load_agenda(user_id):
    with closing(_conn()) as c:
        r = c.execute("SELECT * FROM agendas WHERE user_id=?", (user_id,)).fetchone()
    return _agenda_row(r)


def get_agenda_by_token(token):
    with closing(_conn()) as c:
        r = c.execute("SELECT * FROM agendas WHERE share_token=?", (token,)).fetchone()
    return _agenda_row(r)


def regenerate_token(user_id):
    token = secrets.token_urlsafe(8)
    with closing(_conn()) as c:
        c.execute("UPDATE agendas SET share_token=? WHERE user_id=?", (token, user_id))
        c.commit()
    return token


def set_notice(user_id, text):
    with closing(_conn()) as c:
        c.execute("UPDATE agendas SET notice=?, notice_at=?, updated=? WHERE user_id=?",
                  (text, _now() if text else "", _now(), user_id))
        c.commit()


# ---------------- alerts ----------------
def add_alert(user_id, level, text):
    with closing(_conn()) as c:
        c.execute("INSERT INTO alerts (user_id, created, level, text) VALUES (?,?,?,?)",
                  (user_id, datetime.now().strftime("%d %b %Y, %H:%M"), level, text))
        c.commit()


def get_alerts(user_id, limit=30):
    with closing(_conn()) as c:
        rows = c.execute(
            "SELECT created, level, text FROM alerts WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [tuple(r) for r in rows]


# ---------------- bookings ----------------
def add_booking(user_id, b):
    vals = [b.get(k, "") for k in BOOKING_COLS]
    placeholders = ", ".join("?" for _ in BOOKING_COLS)
    with closing(_conn()) as c:
        c.execute(
            f"INSERT INTO bookings (user_id, {', '.join(BOOKING_COLS)}, status, created) "
            f"VALUES (?, {placeholders}, 'Requested', ?)",
            (user_id, *vals, _now()),
        )
        c.commit()


def list_bookings(user_id):
    with closing(_conn()) as c:
        rows = c.execute("SELECT * FROM bookings WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()
    return [dict(r) for r in rows]


def set_booking_status(user_id, booking_id, status):
    with closing(_conn()) as c:
        c.execute("UPDATE bookings SET status=? WHERE id=? AND user_id=?", (status, booking_id, user_id))
        c.commit()


def stats(user_id):
    with closing(_conn()) as c:
        b = c.execute("SELECT COUNT(*) AS n, SUM(status='Confirmed') AS ok FROM bookings WHERE user_id=?",
                      (user_id,)).fetchone()
        a = c.execute("SELECT COUNT(*) AS n FROM alerts WHERE user_id=?", (user_id,)).fetchone()
    return {"bookings": b["n"] or 0, "confirmed": b["ok"] or 0, "alerts": a["n"] or 0}