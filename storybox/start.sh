#!/usr/bin/env sh
# Запуск на macOS / Linux
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Первый запуск: ставлю всё нужное, это займёт 1-3 минуты..."
  python3 -m venv .venv || { echo "Нужен Python 3.9+: https://www.python.org/downloads/"; exit 1; }
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -r requirements.txt || { echo "Не получилось установить библиотеки"; exit 1; }
fi
.venv/bin/python -m pip install -q -U yt-dlp >/dev/null 2>&1
exec .venv/bin/python app.py
