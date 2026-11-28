"""Minimal local operational log; message bodies and attachments are never stored."""
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

def data_dir():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    path = base / "EitaaMassage"
    path.mkdir(parents=True, exist_ok=True)
    return path

def connect():
    db = sqlite3.connect(data_dir() / "eitaamassage.sqlite3")
    db.execute("""CREATE TABLE IF NOT EXISTS send_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sent_at TEXT NOT NULL, phone TEXT NOT NULL,
        result TEXT NOT NULL, error_type TEXT NOT NULL DEFAULT ''
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS blocked_numbers (
        phone TEXT PRIMARY KEY, added_at TEXT NOT NULL
    )""")
    db.commit()
    return db

def is_blocked(phone):
    with connect() as db:
        return db.execute("SELECT 1 FROM blocked_numbers WHERE phone=?", (phone,)).fetchone() is not None

def block_number(phone):
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO blocked_numbers(phone, added_at) VALUES (?,?)",
                   (phone, datetime.now(timezone.utc).isoformat()))
        db.commit()

def unblock_number(phone):
    with connect() as db:
        db.execute("DELETE FROM blocked_numbers WHERE phone=?", (phone,))
        db.commit()

def record_result(phone, result, error_type=""):
    with connect() as db:
        db.execute("INSERT INTO send_log(sent_at,phone,result,error_type) VALUES (?,?,?,?)",
                   (datetime.now(timezone.utc).isoformat(), phone, result, error_type[:500]))
        db.commit()

def recent_log(limit=200):
    with connect() as db:
        return db.execute("SELECT sent_at, phone, result, error_type FROM send_log ORDER BY id DESC LIMIT ?",
                          (int(limit),)).fetchall()
