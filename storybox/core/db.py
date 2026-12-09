"""Локальная база статистики историй (SQLite). Зрители сохраняются навсегда,
даже когда Telegram перестаёт их показывать."""
import sqlite3
import threading
from collections import Counter, defaultdict
from datetime import datetime

from . import config

_lock = threading.Lock()
_conn = sqlite3.connect(config.DB_FILE, check_same_thread=False)
_conn.row_factory = sqlite3.Row
_conn.executescript("""
CREATE TABLE IF NOT EXISTS stories(
  peer TEXT, id INTEGER, date INTEGER, expire INTEGER, caption TEXT, kind TEXT,
  views INTEGER, reactions INTEGER, forwards INTEGER, updated INTEGER,
  PRIMARY KEY(peer, id));
CREATE TABLE IF NOT EXISTS viewers(
  peer TEXT, story_id INTEGER, user_id INTEGER, name TEXT, username TEXT,
  date INTEGER, reaction TEXT,
  PRIMARY KEY(peer, story_id, user_id));
CREATE TABLE IF NOT EXISTS schedule(
  id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT, caption TEXT, opts TEXT,
  run_at INTEGER, status TEXT, error TEXT, story_id INTEGER, title TEXT, created INTEGER);
""")


def query(sql, params=()):
    with _lock:
        return [dict(r) for r in _conn.execute(sql, params)]


def execute(sql, params=()):
    with _lock, _conn:
        return _conn.execute(sql, params).lastrowid


def save_stories(peer, stories):
    now = int(datetime.now().timestamp())
    with _lock, _conn:
        _conn.executemany(
            """INSERT INTO stories VALUES(?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(peer, id) DO UPDATE SET caption=excluded.caption,
               views=MAX(views, excluded.views), reactions=MAX(reactions, excluded.reactions),
               forwards=MAX(forwards, excluded.forwards), updated=excluded.updated""",
            [(peer, s["id"], s["date"], s["expire"], s["caption"], s["kind"], s["views"],
              s["reactions_count"], s["forwards"], now) for s in stories])


def save_viewers(peer, story_id, rows):
    with _lock, _conn:
        _conn.executemany(
            """INSERT INTO viewers VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(peer, story_id, user_id) DO UPDATE SET name=excluded.name,
               username=excluded.username, date=excluded.date,
               reaction=CASE WHEN excluded.reaction != '' THEN excluded.reaction ELSE reaction END""",
            [(peer, story_id, r["user_id"], r["name"], r["username"], r["date"], r["reaction"]) for r in rows])


def get_viewers(peer, story_id):
    with _lock:
        cur = _conn.execute(
            "SELECT user_id, name, username, date, reaction FROM viewers WHERE peer=? AND story_id=? "
            "ORDER BY reaction != '' DESC, date DESC", (peer, story_id))
        return [dict(r) for r in cur]


def get_stories(peer):
    with _lock:
        cur = _conn.execute("SELECT * FROM stories WHERE peer=? ORDER BY date DESC", (peer,))
        return [dict(r) for r in cur]


def analytics(peer):
    stories = get_stories(peer)
    with _lock:
        top = [dict(r) for r in _conn.execute(
            """SELECT user_id, MAX(name) AS name, MAX(username) AS username, COUNT(*) AS seen,
                      SUM(reaction != '') AS reacted, MAX(date) AS last
               FROM viewers WHERE peer=? GROUP BY user_id
               ORDER BY seen DESC, reacted DESC, last DESC LIMIT 100""", (peer,))]
        unique = _conn.execute("SELECT COUNT(DISTINCT user_id) FROM viewers WHERE peer=?",
                               (peer,)).fetchone()[0]
        emoji = Counter({r[0]: r[1] for r in _conn.execute(
            "SELECT reaction, COUNT(*) FROM viewers WHERE peer=? AND reaction != '' GROUP BY reaction",
            (peer,))})
        with_viewers = {r[0] for r in _conn.execute(
            "SELECT DISTINCT story_id FROM viewers WHERE peer=?", (peer,))}

    total_views = sum(s["views"] for s in stories)
    by_hour = defaultdict(list)
    for s in stories:
        by_hour[datetime.fromtimestamp(s["date"]).hour].append(s["views"])
    best_hours = sorted(({"hour": h, "avg": round(sum(v) / len(v)), "count": len(v)}
                         for h, v in by_hour.items()), key=lambda x: -x["avg"])[:3]
    recent = stories[:30][::-1]
    return {
        "totals": {
            "stories": len(stories),
            "views": total_views,
            "avg_views": round(total_views / len(stories)) if stories else 0,
            "reactions": sum(s["reactions"] for s in stories),
            "unique_viewers": unique,
            "stories_with_viewers": len(with_viewers),
        },
        "series": [{"id": s["id"], "date": s["date"], "views": s["views"], "reactions": s["reactions"],
                    "caption": s["caption"]} for s in recent],
        "top_viewers": top,
        "top_stories": sorted(stories, key=lambda s: -s["views"])[:10],
        "best_hours": best_hours,
        "emoji": emoji.most_common(8),
    }
