@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py -3
if not exist ".venv\Scripts\python.exe" (
  echo Первый запуск: ставлю всё нужное, это займёт 1-3 минуты...
  %PY% -m venv .venv || goto nopython
  ".venv\Scripts\python.exe" -m pip install -q --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto fail
)
echo Проверяю обновления загрузчика...
".venv\Scripts\python.exe" -m pip install -q -U yt-dlp >nul 2>nul
".venv\Scripts\python.exe" app.py
pause
exit /b

:nopython
echo.
echo Не найден Python. Скачай его с https://www.python.org/downloads/
echo При установке поставь галочку "Add python.exe to PATH", потом запусти start.bat снова.
pause
exit /b

:fail
echo.
echo Не получилось установить библиотеки. Проверь интернет и запусти start.bat снова.
pause
