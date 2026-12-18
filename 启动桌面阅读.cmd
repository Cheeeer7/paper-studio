@echo off
setlocal
set "APP=%~dp0desktop\bin\PaperStudio.exe"
if not exist "%APP%" (
  echo 找不到Paper Studio桌面程序，请先运行desktop\build.ps1。
  pause
  exit /b 1
)
start "" "%APP%"
