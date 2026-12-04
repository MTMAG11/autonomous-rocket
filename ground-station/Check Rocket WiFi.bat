@echo off
rem Join the RocketAvionics network, then double-click this.
cd /d "%~dp0"
".venv\Scripts\python.exe" wifi_check.py
if errorlevel 1 pause
