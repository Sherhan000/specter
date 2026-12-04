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
import traceback
import webbrowser
from concurrent.futures import TimeoutError as FutureTimeout

from flask import Flask, abort, jsonify, request, send_file, send_from_directory
from werkzeug.exceptions import HTTPException

from core import config, downloader, editor, jobs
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
    return jsonify(settings=config.load(), ffmpeg=ffmpeg_ok,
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
                          "width": info["width"], "height": info["height"], "has_audio": info["has_audio"]})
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
    res = downloader.download(job, url)
    if audio:
        videos = [f for f in res["files"] if editor.kind_of(f) == "video"]
        if not videos:
            raise UserError("Не нашёл видео, из которого достать звук")
        res["files"] = [editor.extract_audio(job, v)["path"] for v in videos]
    return res


@app.post("/api/download")
def download():
    b = body()
    return jsonify(job=jobs.start("download", "Скачивание", _download_job, b.get("url"), bool(b.get("audio"))))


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


def _publish_job(job, rel, prepare, fit, **kw):
    path = config.safe_path(rel)
    if not path.is_file():
        raise UserError("Файл не найден")
    st = TG.status()
    if not st.get("authorized"):
        raise UserError(st.get("error") or "Сначала войди в Telegram в Настройках")
    kind = editor.kind_of(path)
    if kind not in ("video", "image"):
        raise UserError("В историю можно выложить только видео или картинку")
    info = editor.probe(path)
    ready = (kind == "image" and path.suffix.lower() in (".jpg", ".jpeg", ".png")) or (
        kind == "video" and path.suffix.lower() == ".mp4" and info["duration"] <= editor.STORY_MAX_SEC
        and (info["width"], info["height"]) == (720, 1280))
    base = 0
    if prepare and not ready or (kind == "image" and path.suffix.lower() not in (".jpg", ".jpeg", ".png")):
        def sub(p=None, m=None):
            job(p * 0.4 if p is not None else None, "Готовлю для сторис...")
        r = editor.render(sub, rel, {"story_ready": True, "aspect": "9:16", "fit": fit or "blur",
                                     "format": "mp4" if kind == "video" else "jpg"})
        path, base = config.safe_path(r["path"]), 40
    elif kind == "video" and (path.suffix.lower() != ".mp4" or info["duration"] > editor.STORY_MAX_SEC):
        raise UserError("Видео должно быть MP4 и не длиннее 60 секунд. "
                        "Включи «Подготовить для сторис» или обрежь в Монтаже.")
    return TG.publish(job, path, base=base, **kw)


@app.post("/api/tg/publish")
def tg_publish():
    b = body()
    return jsonify(job=jobs.start(
        "publish", "Публикация истории", _publish_job, b.get("path", ""), bool(b.get("prepare", True)),
        b.get("fit", "blur"), caption=(b.get("caption") or "")[:2048], privacy=b.get("privacy", "all"),
        period_h=int(b.get("period") or 24), pinned=bool(b.get("pinned")), peer_id=b.get("peer", "me"),
        noforwards=bool(b.get("noforwards"))))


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
    app.run(host="127.0.0.1", port=PORT, threaded=True)


if __name__ == "__main__":
    main()
