"""Папки и настройки. Всё хранится локально: storybox/data
или, в версии .exe, папка StoryBox_data рядом с StoryBox.exe."""
import json
import sys
import threading
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # запущено как StoryBox.exe
# где лежат static/ (внутри exe — во временной папке распаковки)
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def _data_dir():
    if not FROZEN:
        return Path(__file__).resolve().parent.parent / "data"
    for d in (Path(sys.executable).resolve().parent / "StoryBox_data", Path.home() / "StoryBox_data"):
        try:
            d.mkdir(parents=True, exist_ok=True)
            (d / ".write_test").write_text("ok")
            (d / ".write_test").unlink()
            return d
        except OSError:
            continue
    raise SystemExit("Не получилось создать папку для файлов StoryBox")


DATA = _data_dir()
MEDIA = DATA / "media"
FOLDERS = {
    "downloads": MEDIA / "downloads",  # скачанное по ссылке
    "edits": MEDIA / "edits",          # результат монтажа
    "stories": MEDIA / "stories",      # скачанные истории из Telegram
    "uploads": MEDIA / "uploads",      # свои файлы и музыка
}
THUMBS = DATA / "thumbs"
SETTINGS_FILE = DATA / "settings.json"
SESSION_FILE = DATA / "telegram"  # telethon сам добавит .session
DB_FILE = DATA / "stats.db"

for _d in (DATA, MEDIA, THUMBS, *FOLDERS.values()):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULTS = {
    "api_id": "",
    "api_hash": "",
    "cookies_browser": "",   # firefox / chrome / edge ... для Instagram
    "auto_refresh_min": 30,  # как часто сохранять зрителей активных историй
    "watermark": "",         # мой знак на видео, например @mychannel
    "caption_mode": "author",  # подпись в автопилоте: none / author / title / custom
    "caption_custom": "",
    "spread_min": 60,        # автопилот: интервал между историями при планировании
}

_lock = threading.Lock()


def load():
    with _lock:
        data = dict(DEFAULTS)
        if SETTINGS_FILE.exists():
            try:
                data.update(json.loads(SETTINGS_FILE.read_text("utf-8")))
            except (ValueError, OSError):
                pass
        return data


def save(update):
    with _lock:
        data = dict(DEFAULTS)
        if SETTINGS_FILE.exists():
            try:
                data.update(json.loads(SETTINGS_FILE.read_text("utf-8")))
            except (ValueError, OSError):
                pass
        for k in DEFAULTS:
            if k in update:
                data[k] = update[k]
        SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
        return data


def safe_path(rel):
    """Путь внутри data/media, иначе ошибка (защита от ../)."""
    p = (MEDIA / rel).resolve()
    if MEDIA.resolve() not in p.parents:
        raise UserError("Неверный путь к файлу")
    return p


def rel_path(p):
    return Path(p).resolve().relative_to(MEDIA.resolve()).as_posix()


class UserError(Exception):
    """Ошибка, которую можно показать пользователю как есть."""
