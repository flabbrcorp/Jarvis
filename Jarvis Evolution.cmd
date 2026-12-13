@echo off
cd /d "%~dp0"
start "" "C:\Python315\pythonw.exe" -I -B evolution.py
timeout /t 1 /nobreak >nul
start "" "http://127.0.0.1:18746/"
