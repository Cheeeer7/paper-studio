@echo off
setlocal
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0start_reader.py"
if errorlevel 1 pause
