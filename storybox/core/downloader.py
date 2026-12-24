"""Скачивание по ссылке через yt-dlp: TikTok, Instagram, YouTube, X, VK и ещё ~1000 сайтов."""
import re
import threading
import time
from pathlib import Path

import yt_dlp

from . import config, editor
from .config import UserError
from .jobs import sub

_slots = threading.Semaphore(3)  # не больше 3 скачиваний одновременно
URL_RE = re.compile(r"https?://[^\s<>\"']+")


def find_urls(text):
    """Все ссылки из текста, без повторов, в том же порядке."""
    seen, out = set(), []
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(").,;!?»")
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def _opts(extra=None):
    s = config.load()
    o = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "ffmpeg_location": editor.FFMPEG,
        "noplaylist": True,
        "playlistend": 20,  # карусель Instagram — до 20 элементов
        "windowsfilenames": True,
        "socket_timeout": 30,
        "retries": 5,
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
    if "timed out" in low or "connection" in low:
        return "Нет связи с сайтом. Проверь интернет и попробуй снова."
    return "Не получилось скачать: " + msg.replace("ERROR: ", "")[:300]


def _summary(i):
    entries = [e for e in (i.get("entries") or []) if e]
    first = entries[0] if entries else i
    return {
        "title": i.get("title") or first.get("title") or "",
        "uploader": i.get("uploader") or i.get("channel") or first.get("uploader") or "",
        "uploader_id": i.get("uploader_id") or first.get("uploader_id") or "",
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


def can_impersonate():
    """Есть ли curl_cffi: без него TikTok иногда отдаёт пустышку вместо видео."""
    try:
        import curl_cffi  # noqa: F401
        return True
    except ImportError:
        return False


def _check_url(url):
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise UserError("Вставь ссылку, начинающуюся с https://")
    return url


def info(url):
    url = _check_url(url)
    try:
        with yt_dlp.YoutubeDL(_opts({"skip_download": True})) as y:
            return _summary(y.extract_info(url, download=False))
    except yt_dlp.utils.DownloadError as e:
        raise UserError(_nice_error(e)) from e


def _mb(n):
    n = float(n or 0)
    return f"{n / 1e6:.1f} МБ" if n >= 1e5 else f"{n / 1e3:.0f} КБ"


def _eta(s):
    s = int(s or 0)
    return f"{s // 60} мин {s % 60} с" if s >= 60 else f"{s} с"


_FORMATS = [  # сначала H.264 — его показывает любой браузер, плеер и Telegram
    "b[vcodec^=avc][ext=mp4]", "b[vcodec^=h264]", "bv*[vcodec^=avc]+ba[ext=m4a]",
    "b[ext=mp4]", "bv*[ext=mp4]+ba[ext=m4a]", "bv*+ba", "b",
]


def _format_spec(bad):
    skip = "".join(f"[format_id!={f}]" for f in sorted(bad) if f and re.fullmatch(r"[\w.\-]+", f))
    out = []
    for f in _FORMATS:
        if "+" in f:
            v, a = f.split("+", 1)
            out.append(f"{v}{skip}+{a}")
        else:
            out.append(f + skip)
    return "/".join(out)


def _valid(p):
    """Настоящий ли это файл, а не заглушка от сайта."""
    try:
        if p.stat().st_size < 4096:
            return False
        if editor.kind_of(p) == "other":
            return True
        info = editor.probe(p)
        return info["has_video"] or info["has_audio"]
    except OSError:
        return False


def download(progress, url, on_info=None):
    """Скачать по ссылке. progress получает этапы, скорость и сколько осталось.
    on_info(dict) вызывается сразу, как только известны название и обложка."""
    url = _check_url(url)
    seen = set()
    out_dir = config.FOLDERS["downloads"]
    progress(-1, "В очереди...")
    with _slots:
        progress(-1, "Ищу видео по ссылке...")

        def hook(d):
            inf = d.get("info_dict") or {}
            if on_info and inf.get("id") not in seen:
                seen.add(inf.get("id"))
                try:
                    on_info({"title": inf.get("title") or inf.get("description") or "",
                             "thumbnail": inf.get("thumbnail") or "",
                             "uploader": inf.get("uploader") or inf.get("channel") or ""})
                except Exception:  # noqa: BLE001 — подписи не важнее скачивания
                    pass
            fmts = inf.get("requested_formats") or []
            n = len(fmts) or 1
            idx = next((k for k, f in enumerate(fmts) if f.get("format_id") == inf.get("format_id")), 0)
            what = ("видео" if idx == 0 else "звук") if n > 1 else ""
            # несколько файлов по одной ссылке (карусель, плейлист)
            n_ent = int(inf.get("n_entries") or 0)
            ent = int(inf.get("playlist_index") or 0)
            if n_ent > 1 and ent:
                what = (what + f" (файл {ent} из {n_ent})").strip()
                idx, n = (ent - 1) * n + idx, n * n_ent
            if d.get("status") == "downloading":
                done = d.get("downloaded_bytes") or 0
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                frac = None
                if total:
                    frac = min(1.0, done / total)
                elif d.get("fragment_count"):
                    frac = min(1.0, (d.get("fragment_index") or 0) / d["fragment_count"])
                bits = [f"{_mb(done)} из {_mb(total)}" if total else _mb(done)]
                if d.get("speed"):
                    bits.append(f"{_mb(d['speed'])}/с")
                if frac is not None and d.get("eta") is not None:
                    bits.append(f"осталось {_eta(d['eta'])}")
                label = f"Скачиваю {what}".strip() + ": " + " · ".join(bits)
                progress(-1 if frac is None else (idx + frac) / n * 90, label)
            elif d.get("status") == "finished":
                progress((idx + 1) / n * 90, "Скачано")

        def pp_hook(d):
            if d.get("status") == "started":
                name = d.get("postprocessor") or ""
                progress(-1, "Склеиваю видео и звук..." if name == "Merger" else "Обрабатываю файл...")

        bad = set()  # форматы, которые прислали битый файл
        for attempt in range(4):
            started = time.time()
            opts = _opts({
                "outtmpl": str(out_dir / "%(extractor_key)s_%(uploader,channel|user).30s_%(id)s.%(ext)s"),
                "format": _format_spec(bad),
                "merge_output_format": "mp4",
                "progress_hooks": [hook],
                "postprocessor_hooks": [pp_hook],
            })
            try:
                with yt_dlp.YoutubeDL(opts) as y:
                    i = y.extract_info(url, download=True)
            except yt_dlp.utils.DownloadError as e:
                if bad and "requested format is not available" in str(e).lower():
                    raise UserError("Сайт прислал битый файл. Попробуй позже.") from e
                raise UserError(_nice_error(e)) from e

            files, broken = [], set()
            for entry in (i.get("entries") or [i]):
                if not entry:
                    continue
                for rd in entry.get("requested_downloads") or []:
                    fp = rd.get("filepath")
                    if fp and Path(fp).exists():
                        if _valid(Path(fp)):
                            files.append(Path(fp))
                        else:  # сайт отдал заглушку вместо видео — пробуем другой вариант
                            Path(fp).unlink(missing_ok=True)
                            broken.update(str(rd.get("format_id") or "").split("+"))
            if not files and not broken:  # запасной путь: всё новое в папке
                files = [p for p in out_dir.iterdir() if p.is_file() and p.stat().st_mtime >= started - 1
                         and editor.kind_of(p) != "other" and _valid(p)]
            if files or not broken - bad:
                break
            bad |= broken
            progress(-1, "Файл пришёл битым, пробую другой вариант...")
    if not files:
        raise UserError("Файл не скачался")

    # H.265 / VP9 / AV1 многие браузеры и плееры не показывают — делаем обычный MP4
    out = []
    for f in files:
        out.append(editor.to_h264(sub(progress, 90, 99.5), f))
    progress(100, "Готово")
    return {"info": _summary(i), "files": [config.rel_path(p) for p in out]}
