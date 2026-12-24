"""Проверка запущенного StoryBox: страница, ffmpeg, монтаж, скачивание.
Запуск: python tools/smoke_test.py <папка StoryBox_data или data>"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import imageio_ffmpeg

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # консоль Windows в CI — cp1252
B = "http://127.0.0.1:8765"
data = Path(sys.argv[1])


def get(path):
    return urllib.request.urlopen(B + path, timeout=60).read()


def post(path, payload):
    req = urllib.request.Request(B + path, json.dumps(payload).encode(),
                                 {"X-StoryBox": "1", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))


def wait(started):
    job = started["job"]
    for _ in range(600):
        r = json.loads(get("/api/jobs/" + job))
        if r["status"] != "running":
            return r
        time.sleep(0.5)
    raise SystemExit("задача зависла")


for _ in range(120):
    try:
        get("/api/status")
        break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("сервер не запустился")

assert b"StoryBox" in get("/"), "нет страницы"
assert b"barChart" in get("/static/app.js"), "нет app.js"
status = json.loads(get("/api/status"))
assert status["ffmpeg"], "ffmpeg не найден"
print("страница и ffmpeg: ok")

up = data / "media" / "uploads"
up.mkdir(parents=True, exist_ok=True)
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=4",
                "-f", "lavfi", "-i", "sine=duration=4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", str(up / "тест видео.mp4")], check=True)
r = wait(post("/api/edit", {"path": "uploads/тест видео.mp4",
                            "ops": {"story_ready": True, "text": "Проверка", "fade_in": 1}}))
assert r["status"] == "done", r
print("монтаж: ok", r["result"]["name"])
r = wait(post("/api/concat", {"paths": ["uploads/тест видео.mp4", r["result"]["path"]]}))
assert r["status"] == "done", r
print("склейка: ok")
print("telegram:", json.loads(get("/api/tg/status")))

# расписание: подготовка к истории (9:16, водяной знак) и постановка в очередь без Telegram
post("/api/settings", {"watermark": "@test"})
r = wait(post("/api/tg/publish", {"path": "uploads/тест видео.mp4", "when": int(time.time()) + 86400,
                                  "caption": "Тест", "split": True, "watermark": True}))
assert r["status"] == "done" and r["result"]["scheduled"] == 1, r
items = [i for i in json.loads(get("/api/schedule")) if i["status"] == "pending"]
assert items, "расписание пустое"
post("/api/schedule/cancel", {"id": items[0]["id"]})
assert json.loads(get("/api/best_time"))["hour"] == 19
print("расписание: ok")

# скачивание зависит от сети и сайта, поэтому не роняет проверку
r = wait(post("/api/download", {"url": "https://www.tiktok.com/@scout2015/video/6718335390845095173"}))
print("скачивание TikTok:", r["status"], r.get("error") or r["result"]["files"])
print("маскировка под браузер (curl_cffi):", json.loads(get("/api/status")).get("impersonate"))
print("ВСЁ ОК")
