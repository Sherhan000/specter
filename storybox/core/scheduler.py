"""Отложенные истории: публикуются сами в нужное время, пока StoryBox открыт."""
import json
import threading
import time
from datetime import datetime, timedelta

from . import db, jobs, publisher

MISSED_AFTER = 12 * 3600  # если программа была закрыта дольше — не публикуем молча, а помечаем
PUBLISH_KEYS = ("privacy", "period_h", "pinned", "peer_id", "noforwards")
_started = False


def add(parts, run_at, caption, opts, title=""):
    """Запланировать файлы (части одной серии идут подряд). Возвращает id записей."""
    clean = {k: opts[k] for k in PUBLISH_KEYS if k in opts}
    ids, n = [], len(parts)
    for i, rel in enumerate(parts):
        ids.append(db.execute(
            "INSERT INTO schedule(path, caption, opts, run_at, status, error, story_id, title, created) "
            "VALUES(?,?,?,?, 'pending', '', NULL, ?, ?)",
            (rel, publisher.part_caption(caption, i + 1, n), json.dumps(clean), int(run_at),
             title[:200], int(time.time()))))
    return ids


def items():
    rows = db.query("SELECT * FROM schedule ORDER BY (status IN ('pending','running')) DESC, "
                    "CASE WHEN status IN ('pending','running') THEN run_at END ASC, run_at DESC LIMIT 300")
    for r in rows:
        r["opts"] = json.loads(r["opts"] or "{}")
    return rows


def cancel(item_id):
    db.execute("UPDATE schedule SET status='canceled' WHERE id=? AND status IN ('pending','missed','error')",
               (int(item_id),))


def run_now(item_id):
    db.execute("UPDATE schedule SET status='pending', run_at=?, error='' WHERE id=? "
               "AND status IN ('pending','missed','error')", (int(time.time()), int(item_id)))


def clear_finished():
    db.execute("DELETE FROM schedule WHERE status IN ('done','canceled')")


def pending_count():
    return db.query("SELECT COUNT(*) AS n FROM schedule WHERE status='pending'")[0]["n"]


def best_time(analytics):
    """Ближайшее «лучшее время» по статистике (или 19:00, если статистики ещё нет)."""
    hours = analytics.get("best_hours") or []
    hour = hours[0]["hour"] if hours else 19
    now = datetime.now()
    t = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if t <= now + timedelta(minutes=5):
        t += timedelta(days=1)
    day = "сегодня" if t.date() == now.date() else "завтра"
    return {"hour": hour, "ts": int(t.timestamp()), "label": f"{day} в {hour:02d}:00",
            "has_data": bool(hours), "avg": hours[0]["avg"] if hours else None}


def _publish_item(job, tg, row):
    try:
        ids = publisher.publish(job, tg, [row["path"]], caption=row["caption"], **json.loads(row["opts"] or "{}"))
        db.execute("UPDATE schedule SET status='done', story_id=? WHERE id=?", (ids[0] if ids else None, row["id"]))
        return {"story_id": ids[0] if ids else None}
    except Exception as e:
        db.execute("UPDATE schedule SET status='error', error=? WHERE id=?", (str(e)[:500], row["id"]))
        raise


def _tick(tg):
    now = time.time()
    for row in db.query("SELECT * FROM schedule WHERE status='pending' AND run_at<=? ORDER BY run_at, id", (now,)):
        if now - row["run_at"] > MISSED_AFTER:
            db.execute("UPDATE schedule SET status='missed' WHERE id=?", (row["id"],))
            continue
        db.execute("UPDATE schedule SET status='running' WHERE id=?", (row["id"],))
        jobs.start("publish", "История по расписанию", _publish_item, tg, row)


def start(tg):
    global _started
    if _started:
        return
    _started = True
    # если программу закрыли во время публикации — вернуть в очередь
    db.execute("UPDATE schedule SET status='pending' WHERE status='running'")

    def loop():
        while True:
            try:
                _tick(tg)
            except Exception:  # noqa: BLE001
                import traceback
                traceback.print_exc()
            time.sleep(15)

    threading.Thread(target=loop, daemon=True, name="scheduler").start()
