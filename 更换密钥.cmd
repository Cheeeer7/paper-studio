@echo off
setlocal
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0paper.py" set-key
if errorlevel 1 pause
