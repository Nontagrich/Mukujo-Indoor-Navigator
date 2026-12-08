@echo off
rem Double-click launcher for the Mukujo kiosk (see start_kiosk.ps1 for options).
powershell -ExecutionPolicy Bypass -File "%~dp0start_kiosk.ps1" %*
pause
