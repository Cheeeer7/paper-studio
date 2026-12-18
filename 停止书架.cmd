@echo off
setlocal
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0shelf_server.py" stop
if errorlevel 1 (pause & exit /b 1)
