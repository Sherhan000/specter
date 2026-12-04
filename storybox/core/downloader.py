"""Скачивание по ссылке через yt-dlp: TikTok, Instagram, YouTube, X, VK и ещё ~1000 сайтов."""
import time
from pathlib import Path

import yt_dlp

from . import config
from .config import UserError
from .editor import FFMPEG


def _opts(extra=None):
    s = config.load()
    o = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "ffmpeg_location": FFMPEG,
        "noplaylist": True,
        "playlistend": 20,  # карусель Instagram — до 20 элементов
        "windowsfilenames": True,
        "socket_timeout": 30,
    }
    if s.get("cookies_browser"):
        o["cookiesfrombrowser"] = (s["cookies_browser"],)
    cookie_file = config.DATA / "cookies.txt"
    if cookie_file.exists():
        o["cookiefile"] = str(cookie_file)
    o.update(extra or {})
    return o


def _nice_error(e):
    msg = str(e)
    low = msg.lower()
    if "login" in low or "cookies" in low or "private" in low or "rate-limit" in low:
        return ("Сайт просит вход. Открой Настройки → «Браузер для cookies», выбери браузер, "
                "где ты вошёл в этот сайт (лучше всего Firefox), и попробуй снова.")
    if "unsupported url" in low:
        return "Эту ссылку не получается скачать: сайт не поддерживается."
    if "could not copy" in low and "cookie" in low:
        return "Не получилось прочитать cookies браузера. Закрой браузер или выбери Firefox."
    return "Не получилось скачать: " + msg.replace("ERROR: ", "")[:300]


def _summary(i):
    entries = [e for e in (i.get("entries") or []) if e]
    first = entries[0] if entries else i
    return {
        "title": i.get("title") or first.get("title") or "",
        "uploader": i.get("uploader") or i.get("channel") or first.get("uploader") or "",
        "site": i.get("extractor_key") or "",
        "url": i.get("webpage_url") or "",
        "duration": first.get("duration"),
        "views": first.get("view_count"),
        "likes": first.get("like_count"),
        "comments": first.get("comment_count"),
        "upload_date": first.get("upload_date"),
        "thumbnail": first.get("thumbnail") or i.get("thumbnail"),
        "items": len(entries) if entries else 1,
    }


def info(url):
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise UserError("Вставь ссылку, начинающуюся с https://")
    try:
        with yt_dlp.YoutubeDL(_opts({"skip_download": True})) as y:
            return _summary(y.extract_info(url, download=False))
    except yt_dlp.utils.DownloadError as e:
        raise UserError(_nice_error(e)) from e


def download(progress, url):
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise UserError("Вставь ссылку, начинающуюся с https://")
    out_dir = config.FOLDERS["downloads"]

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                progress(d.get("downloaded_bytes", 0) * 95 / total, "Скачиваю...")
        elif d.get("status") == "finished":
            progress(96, "Собираю файл...")

    opts = _opts({
        "outtmpl": str(out_dir / "%(extractor_key)s_%(uploader,channel|user).30s_%(id)s.%(ext)s"),
        "format": "bv*[vcodec^=avc]+ba[ext=m4a]/bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "merge_output_format": "mp4",
        "progress_hooks": [hook],
    })
    started = time.time()
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            i = y.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as e:
        raise UserError(_nice_error(e)) from e

    files = []
    for entry in (i.get("entries") or [i]):
        if not entry:
            continue
        for rd in entry.get("requested_downloads") or []:
            fp = rd.get("filepath")
            if fp and Path(fp).exists():
                files.append(Path(fp))
    if not files:  # запасной путь: всё, что появилось в папке за время скачивания
        files = [p for p in out_dir.iterdir() if p.is_file() and p.stat().st_mtime >= started - 1]
    if not files:
        raise UserError("Файл не скачался")
    return {"info": _summary(i), "files": [config.rel_path(p) for p in files]}
