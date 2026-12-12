@echo off
title CarBravo price monitor
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Checking CarBravo every 30 minutes. Keep this window open.
python -m src.scheduler
pause
