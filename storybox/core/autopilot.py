"""Автопилот: ссылки → скачать → подготовить (9:16, части по 60 с, мой знак) → история сейчас или по расписанию."""
import time
import traceback

from . import downloader, editor, publisher, scheduler
from .config import UserError
from .jobs import sub


def run(job, tg, urls, opts):
    if not urls:
        raise UserError("Вставь хотя бы одну ссылку")
    items = [{"url": u, "status": "wait", "progress": 0, "msg": "Ждёт очереди", "title": "",
              "files": [], "parts": 0, "error": "", "run_at": None, "thumbnail": ""} for u in urls[:30]]
    job.data["items"] = items
    start_at = opts.get("when")              # None — сразу, иначе время (epoch)
    spread = max(0, int(opts.get("spread_min") or 0)) * 60
    base = start_at or time.time()
    if not start_at and not spread:
        st = tg.status()
        if not st.get("authorized"):
            raise UserError(st.get("error") or "Сначала войди в Telegram в Настройках")
    publish_opts = {k: opts[k] for k in scheduler.PUBLISH_KEYS if k in opts}
    total = len(items)

    for i, it in enumerate(items):
        def step(p=None, m=None, it=it, i=i):
            if p is not None:
                it["progress"] = p
            if m:
                it["msg"] = m
            job((i + max(0.0, it["progress"]) / 100) / total * 100, f"Ссылка {i + 1} из {total}: {it['msg']}")
        try:
            it["status"] = "download"
            res = downloader.download(sub(step, 0, 45), it["url"], on_info=lambda inf, it=it: it.update(
                title=it["title"] or inf["title"], thumbnail=it.get("thumbnail") or inf["thumbnail"]))
            info = res["info"]
            it["title"] = info.get("title") or it["url"]
            it["files"] = res["files"]
            media = [f for f in res["files"] if editor.kind_of(f) in ("video", "image")]
            if not media:
                raise UserError("Не нашёл видео или фото")
            it["status"] = "prepare"
            parts = []
            for k, f in enumerate(media):
                parts += publisher.prepare(sub(step, 45 + 30 * k / len(media), 45 + 30 * (k + 1) / len(media),
                                               "Готовлю: "), f, fit=opts.get("fit", "blur"),
                                           split=opts.get("split", True), watermark=opts.get("watermark", ""))
            it["parts"] = len(parts)
            caption = publisher.make_caption(opts.get("caption_mode"), opts.get("caption", ""), info)
            run_at = base + i * spread
            if run_at > time.time() + 30:
                scheduler.add(parts, run_at, caption, publish_opts, title=it["title"])
                it["status"], it["run_at"] = "scheduled", int(run_at)
                step(100, "Запланировано")
            else:
                it["status"] = "publish"
                publisher.publish(sub(step, 75, 100), tg, parts, caption=caption, **publish_opts)
                it["status"] = "done"
                step(100, "Опубликовано" if len(parts) == 1 else f"Опубликовано {len(parts)} истории")
        except UserError as e:
            it["status"], it["error"] = "error", str(e)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            it["status"], it["error"] = "error", f"{type(e).__name__}: {e}"
    ok = sum(it["status"] in ("done", "scheduled") for it in items)
    if not ok:
        raise UserError(items[0]["error"] if total == 1 else "Ни одна ссылка не получилась")
    return {"items": items, "ok": ok, "total": total}
