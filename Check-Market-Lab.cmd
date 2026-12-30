@echo off
setlocal
cd /d "%~dp0"
python scripts\windows_runner.py --status
pause
