@echo off
setlocal
cd /d "%~dp0"
call scripts\python-path.cmd
if not defined MLPY goto missing
%MLPY% scripts\windows_runner.py --status
pause
exit /b 0
:missing
echo Please install Python 3.10 or newer and try again.
pause
exit /b 1
