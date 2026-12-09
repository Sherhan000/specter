"""StoryBox — локальная программа: скачать видео по ссылке, смонтировать,
опубликовать историю в Telegram, смотреть свои истории, зрителей и статистику.

Запуск: python app.py  (или start.bat / start.sh) → откроется http://127.0.0.1:8765
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from concurrent.futures import TimeoutError as FutureTimeout

from flask import Flask, abort, jsonify, request, send_file, send_from_directory
from werkzeug.exceptions import HTTPException

from core import autopilot, config, downloader, editor, jobs, publisher, scheduler
from core.config import UserError
from core.tg import Telegram

PORT = int(os.environ.get("STORYBOX_PORT", "8765"))
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

app = Flask(__name__, static_folder=str(config.RES / "static"), static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 ** 3
TG = Telegram()


# ---------- защита: только этот компьютер и только наша страница ----------

@app.before_request
def guard():
    if request.host not in HOSTS:
        abort(403)  # защита от DNS rebinding
    if request.method != "GET":
        origin = request.headers.get("Origin")
        if request.headers.get("X-StoryBox") != "1" or (origin and origin not in {f"http://{h}" for h in HOSTS}):
            abort(403)  # чужие сайты не могут ничего отправить


@app.errorhandler(UserError)
def user_error(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(Exception)
def any_error(e):
    if isinstance(e, HTTPException):
        return e
    traceback.print_exc()
    if isinstance(e, FutureTimeout):
        return jsonify(error="Telegram долго не отвечает. Проверь интернет и попробуй снова."), 504
    return jsonify(error=f"Ошибка: {type(e).__name__}: {e}"), 500


def body():
    return request.get_json(silent=True) or {}


# ---------- страница и файлы ----------

@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/media/<path:rel>")
def media(rel):
    p = config.safe_path(rel)
    if not p.is_file():
        abort(404)
    return send_file(p, as_attachment=bool(request.args.get("dl")), download_name=p.name, conditional=True)


@app.get("/api/thumb")
def thumb():
    p = config.safe_path(request.args.get("path", ""))
    t = editor.thumbnail(p) if p.is_file() else None
    if not t:
        abort(404)
    return send_file(t, max_age=86400)


@app.get("/api/status")
def status():
    ffmpeg_ok = os.path.isfile(editor.FFMPEG) or bool(shutil.which(editor.FFMPEG))
    return jsonify(settings=config.load(), ffmpeg=ffmpeg_ok, scheduled=scheduler.pending_count(),
                   impersonate=downloader.can_impersonate(),
                   folders={k: str(v) for k, v in config.FOLDERS.items()})


@app.post("/api/settings")
def settings():
    return jsonify(config.save(body()))


@app.get("/api/library")
def library():
    items = []
    for folder, d in config.FOLDERS.items():
        for p in d.iterdir():
            kind = editor.kind_of(p)
            if not p.is_file() or kind == "other":
                continue
            st = p.stat()
            if st.st_size == 0:
                continue  # файл ещё создаётся
            try:
                info = editor.probe(p)
            except OSError:
                continue
            items.append({"path": config.rel_path(p), "name": p.name, "folder": folder, "kind": kind,
                          "size": st.st_size, "mtime": st.st_mtime, "duration": info["duration"],
                          "width": info["width"], "height": info["height"], "has_audio": info["has_audio"],
                          "vcodec": info["vcodec"]})
    items.sort(key=lambda x: -x["mtime"])
    return jsonify(items)


@app.post("/api/library/delete")
def library_delete():
    p = config.safe_path(body().get("path", ""))
    if p.is_file():
        p.unlink()
    return jsonify(ok=True)


@app.post("/api/upload")
def upload():
    saved = []
    for f in request.files.getlist("files"):
        name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", os.path.basename(f.filename or "file")).strip(". ") or "file"
        if editor.kind_of(name) == "other":
            raise UserError(f"Этот тип файла не подходит: {name}")
        dest = config.FOLDERS["uploads"] / name
        stem, ext, n = dest.stem, dest.suffix, 1
        while dest.exists():
            dest = config.FOLDERS["uploads"] / f"{stem}_{n}{ext}"
            n += 1
        f.save(dest)
        saved.append(config.rel_path(dest))
    return jsonify(files=saved)


@app.post("/api/open_folder")
def open_folder():
    folder = config.FOLDERS.get(body().get("folder"), config.MEDIA)
    if sys.platform.startswith("win"):
        os.startfile(folder)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])
    return jsonify(ok=True)


# ---------- задачи ----------

@app.get("/api/jobs")
def jobs_list():
    return jsonify(jobs.recent())


@app.get("/api/jobs/<job_id>")
def job_get(job_id):
    j = jobs.get(job_id)
    if not j:
        abort(404)
    return jsonify(j)


# ---------- скачивание ----------

@app.post("/api/download/info")
def download_info():
    return jsonify(downloader.info(body().get("url")))


def _download_job(job, url, audio):
    job.data["url"] = url
    job.data["audio"] = audio
    res = downloader.download(jobs.sub(job, 0, 95 if audio else 100), url,
                              on_info=lambda i: job.data.update({k: v for k, v in i.items() if v}))
    job.data["title"] = res["info"].get("title") or ""
    job.data["thumbnail"] = res["info"].get("thumbnail") or ""
    if audio:
        videos = [f for f in res["files"] if editor.kind_of(f) == "video"]
        if not videos:
            raise UserError("Не нашёл видео, из которого достать звук")
        res["files"] = [editor.extract_audio(jobs.sub(job, 95, 100), v)["path"] for v in videos]
    return res


def _urls_from(b):
    urls = downloader.find_urls("\n".join([b.get("text") or "", b.get("url") or "", *(b.get("urls") or [])]))
    if not urls:
        raise UserError("Вставь ссылку, начинающуюся с https://")
    return urls[:30]


@app.post("/api/download")
def download():
    b = body()
    ids = [jobs.start("download", "Скачивание", _download_job, u, bool(b.get("audio"))) for u in _urls_from(b)]
    return jsonify(job=ids[0], jobs=ids)


@app.post("/api/convert")
def convert():
    p = config.safe_path(body().get("path", ""))
    return jsonify(job=jobs.start("edit", "Обычный MP4", lambda job: {
        "path": config.rel_path(editor.to_h264(job, p))}))


# ---------- монтаж ----------

@app.post("/api/edit")
def edit():
    b = body()
    return jsonify(job=jobs.start("edit", "Монтаж", editor.render, b.get("path", ""), b.get("ops") or {}))


@app.post("/api/concat")
def concat():
    b = body()
    return jsonify(job=jobs.start("edit", "Склейка", editor.concat, b.get("paths") or [],
                                  b.get("aspect", "9:16"), b.get("fit", "blur"), bool(b.get("story_ready"))))


@app.post("/api/extract_audio")
def extract_audio():
    return jsonify(job=jobs.start("edit", "Звук в MP3", editor.extract_audio, body().get("path", "")))


# ---------- Telegram ----------

@app.get("/api/tg/status")
def tg_status():
    return jsonify(TG.status())


@app.post("/api/tg/send_code")
def tg_send_code():
    return jsonify(TG.send_code(body().get("phone", "")))


@app.post("/api/tg/sign_in")
def tg_sign_in():
    return jsonify(TG.sign_in(body().get("code", "")))


@app.post("/api/tg/password")
def tg_password():
    return jsonify(TG.password(body().get("password", "")))


@app.post("/api/tg/logout")
def tg_logout():
    return jsonify(TG.logout())


@app.get("/api/tg/peers")
def tg_peers():
    return jsonify(TG.peers())


def _publish_opts(b):
    return {"privacy": b.get("privacy", "all"), "period_h": int(b.get("period") or 24),
            "pinned": bool(b.get("pinned")), "peer_id": b.get("peer", "me"), "noforwards": bool(b.get("noforwards"))}


def _when(b):
    """Когда публиковать: None — сразу; 'best' — лучшее время; число — время (epoch)."""
    w = b.get("when")
    if w in (None, "", "now"):
        return None
    if w == "best":
        return scheduler.best_time(TG.analytics(b.get("peer", "me")))["ts"]
    try:
        return int(float(w))
    except (TypeError, ValueError) as e:
        raise UserError("Неверное время публикации") from e


def _watermark(b):
    return config.load().get("watermark", "") if b.get("watermark") else ""


def _publish_job(job, b):
    when = _when(b)
    if when is None:
        st = TG.status()
        if not st.get("authorized"):
            raise UserError(st.get("error") or "Сначала войди в Telegram в Настройках")
    parts = publisher.prepare(jobs.sub(job, 0, 40, "Готовлю: "), b.get("path", ""), fit=b.get("fit", "blur"),
                              split=bool(b.get("split", True)), watermark=_watermark(b),
                              auto=bool(b.get("prepare", True)))
    caption = (b.get("caption") or "")[:2048]
    if when and when > time.time() + 30:
        scheduler.add(parts, when, caption, _publish_opts(b), title=os.path.basename(b.get("path", "")))
        return {"scheduled": len(parts), "run_at": when}
    ids = publisher.publish(jobs.sub(job, 40, 100), TG, parts, caption=caption, **_publish_opts(b))
    return {"published": len(ids), "story_ids": ids}


@app.post("/api/tg/publish")
def tg_publish():
    b = body()
    return jsonify(job=jobs.start("publish", "Публикация истории", _publish_job, b))


@app.post("/api/autopilot")
def autopilot_start():
    b = body()
    opts = {**_publish_opts(b), "when": _when(b), "spread_min": int(b.get("spread_min") or 0),
            "split": bool(b.get("split", True)), "fit": b.get("fit", "blur"), "watermark": _watermark(b),
            "caption_mode": b.get("caption_mode", "author"), "caption": b.get("caption", "")}
    return jsonify(job=jobs.start("autopilot", "Автопилот", autopilot.run, TG, _urls_from(b), opts))


@app.get("/api/schedule")
def schedule_list():
    return jsonify(scheduler.items())


@app.post("/api/schedule/cancel")
def schedule_cancel():
    scheduler.cancel(body().get("id"))
    return jsonify(ok=True)


@app.post("/api/schedule/run")
def schedule_run():
    scheduler.run_now(body().get("id"))
    return jsonify(ok=True)


@app.post("/api/schedule/clear")
def schedule_clear():
    scheduler.clear_finished()
    return jsonify(ok=True)


@app.get("/api/best_time")
def best_time():
    return jsonify(scheduler.best_time(TG.analytics(request.args.get("peer", "me"))))


@app.get("/api/tg/stories")
def tg_stories():
    return jsonify(TG.stories(request.args.get("peer", "me")))


@app.get("/api/tg/thumb")
def tg_thumb():
    t = TG.thumb(request.args.get("peer", "me"), int(request.args.get("id", 0)))
    if not t:
        abort(404)
    return send_file(t, max_age=86400)


@app.get("/api/tg/viewers")
def tg_viewers():
    return jsonify(TG.viewers(request.args.get("peer", "me"), int(request.args.get("id", 0))))


@app.post("/api/tg/download")
def tg_download():
    b = body()
    ids = [int(i) for i in b.get("ids") or []]
    if not ids:
        raise UserError("Выбери истории")
    return jsonify(job=jobs.start("tg_download", "Скачивание историй", TG.download, b.get("peer", "me"), ids))


@app.post("/api/tg/refresh")
def tg_refresh():
    return jsonify(job=jobs.start("analytics", "Обновление статистики", TG.refresh, body().get("peer", "me")))


@app.get("/api/tg/analytics")
def tg_analytics():
    return jsonify(TG.analytics(request.args.get("peer", "me")))


def main():
    url = f"http://127.0.0.1:{PORT}"
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:  # уже запущен — просто открыть страницу
            print("StoryBox уже запущен, открываю браузер.")
            webbrowser.open(url)
            return
    print(f"\n  StoryBox запущен: {url}\n  Файлы лежат тут: {config.MEDIA}\n  Чтобы выключить, закрой это окно.\n")
    if not os.environ.get("STORYBOX_NO_BROWSER"):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    import logging
    import flask.cli
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # без технических строк в окне
    flask.cli.show_server_banner = lambda *a, **k: None
    scheduler.start(TG)
    app.run(host="127.0.0.1", port=PORT, threaded=True)


if __name__ == "__main__":
    main()
