import json
import sqlite3
import time
import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY, user_id TEXT, state TEXT, started REAL, last_activity REAL,
  ended REAL, end_reason TEXT, info TEXT);
CREATE TABLE IF NOT EXISTS seen(event_id TEXT PRIMARY KEY, at REAL);
"""


def connect():
    c = sqlite3.connect(config.DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def run(sql, args=()):
    c = connect()
    try:
        with c:
            cur = c.execute(sql, args)
            return cur.fetchall(), cur.rowcount
    finally:
        c.close()


def first_time(event_id):
    """LINE 可能重送同一事件，只處理第一次。"""
    return run("INSERT OR IGNORE INTO seen VALUES(?,?)", (event_id, time.time()))[1] == 1


def active(user_id):
    rows, _ = run("SELECT * FROM sessions WHERE user_id=? AND state='in_service'", (user_id,))
    return rows[0] if rows else None


def start(user_id):
    now = time.time()
    run("INSERT INTO sessions(user_id,state,started,last_activity,info) VALUES(?,'in_service',?,?,?)",
        (user_id, now, now, json.dumps({"history": []})))
    return active(user_id)


def save(session_id, info):
    run("UPDATE sessions SET info=? WHERE id=?",
        (json.dumps(info, ensure_ascii=False), session_id))


def touch(session_id):
    run("UPDATE sessions SET last_activity=? WHERE id=?", (time.time(), session_id))


def end(session_id, reason):
    return run("UPDATE sessions SET state='ended', ended=?, end_reason=? "
               "WHERE id=? AND state='in_service'", (time.time(), reason, session_id))[1] == 1
