"""Подготовка файла к истории (9:16, до 60 с, длинное видео → серия частей) и публикация."""
import math
import threading

from . import config, editor
from .config import UserError
from .jobs import sub

PART_SEC = 59.5          # Telegram принимает видео-историю до 60 секунд
_publish_lock = threading.Lock()  # истории уходят строго по очереди


def _is_ready_video(p, info):
    return (p.suffix.lower() == ".mp4" and info["vcodec"] == "h264" and info["duration"] <= 60
            and (info["width"], info["height"]) == (720, 1280))


def prepare(progress, rel, *, fit="blur", split=True, watermark="", auto=True):
    """Вернуть список файлов для публикации (больше одного — если видео разрезано на части)."""
    p = config.safe_path(rel)
    if not p.is_file():
        raise UserError("Файл не найден")
    kind = editor.kind_of(p)
    if kind not in ("video", "image"):
        raise UserError("В историю можно выложить только видео или картинку")
    info = editor.probe(p)
    mark = (watermark or "").strip()
    base = {"story_ready": True, "aspect": "9:16", "fit": fit or "blur", "watermark": mark}

    if kind == "image":
        if not mark and p.suffix.lower() in (".jpg", ".jpeg", ".png") and not auto:
            return [rel]
        if not mark and not auto:
            raise UserError("Эту картинку нужно подготовить: включи «Подготовить автоматически»")
        return [editor.render(progress, rel, {**base, "format": "jpg"})["path"]]

    dur = info["duration"]
    if not auto:
        if not _is_ready_video(p, info) and (p.suffix.lower() != ".mp4" or dur > 60):
            raise UserError("Видео должно быть MP4 и не длиннее 60 секунд. "
                            "Включи «Подготовить автоматически» или обрежь в Монтаже.")
        if not mark:
            return [rel]
    if _is_ready_video(p, info) and not mark:
        return [rel]
    if dur > 60 and split:
        n = math.ceil(dur / PART_SEC)
        seg = dur / n  # равные части: 130 с → 3 × 43 с, а не 60 + 60 + 10
        parts = []
        for i in range(n):
            r = editor.render(sub(progress, i * 100 / n, (i + 1) * 100 / n, f"Часть {i + 1} из {n}: "), rel,
                              {**base, "format": "mp4", "start": i * seg, "end": min(dur, (i + 1) * seg)})
            parts.append(r["path"])
        return parts
    return [editor.render(progress, rel, {**base, "format": "mp4"})["path"]]


def make_caption(mode, custom, info):
    info = info or {}
    author = info.get("uploader_id") or info.get("uploader") or ""
    if author and not author.startswith("@") and " " not in author:
        author = "@" + author
    title = (info.get("title") or "").strip()
    if mode == "author":
        return f"🎬 {author}" if author else ""
    if mode == "title":
        return title[:300]
    if mode == "custom":
        return (custom or "").replace("{author}", author).replace("{title}", title)[:2000]
    return ""


def part_caption(caption, i, n):
    return f"{caption} ({i}/{n})".strip() if n > 1 else caption


def publish(progress, tg, parts, *, caption="", **opts):
    """Опубликовать файлы по порядку. Возвращает id историй."""
    st = tg.status()
    if not st.get("authorized"):
        raise UserError(st.get("error") or "Сначала войди в Telegram в Настройках")
    ids, n = [], len(parts)
    with _publish_lock:
        for i, rel in enumerate(parts):
            step = sub(progress, i * 100 / n, (i + 1) * 100 / n, f"История {i + 1} из {n}: " if n > 1 else "")
            res = tg.publish(step, config.safe_path(rel), caption=part_caption(caption, i + 1, n), **opts)
            ids.append(res.get("story_id"))
    return ids
