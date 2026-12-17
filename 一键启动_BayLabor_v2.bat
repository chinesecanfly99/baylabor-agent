@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONPATH=src
echo 正在清理旧的 8000 端口进程（避免打开缓存旧版）...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000 " ^| findstr "LISTENING"') do taskkill /F /PID %%a >nul 2>&1
echo 正在启动 BayLabor Guard (湾劳智核) v2.0（支持热重载）...
echo 浏览器打开: http://127.0.0.1:8000
start "" http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn baylabor.api:app --host 127.0.0.1 --port 8000 --reload
pause
