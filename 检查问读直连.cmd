@echo off
setlocal
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0tools\check_gateway_cors.py"
pause
