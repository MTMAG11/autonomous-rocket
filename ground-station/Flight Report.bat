@echo off
rem Double-click to pick a log, or drag log files onto this file.
set "PY=%~dp0.venv\Scripts\python.exe"
"%PY%" -m groundstation.report %*
if errorlevel 1 pause
