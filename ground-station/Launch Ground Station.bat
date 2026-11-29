@echo off
rem Double-click to start the ground station (no console window stays open).
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Ground station is not set up: .venv not found in %~dp0
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m groundstation
