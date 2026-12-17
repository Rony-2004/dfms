@echo off
title DFMS Online (keep this window open)
cd /d "%~dp0"
echo Starting DFMS... your browser will open in a few seconds.
echo Close this window to stop.
start "" /min cmd /c "timeout /t 6 >nul & start http://localhost:8000"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
