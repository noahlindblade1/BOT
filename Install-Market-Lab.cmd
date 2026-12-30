@echo off
setlocal
cd /d "%~dp0"
echo Market Lab - five-minute shared scanner
echo The task updates only the public simulation in BOT on GitHub.
echo This never connects to an exchange account. Keep this folder after setup.
echo.
set "NEEDS="
call scripts\python-path.cmd
if not defined MLPY set "NEEDS=Python.Python.3.12"
node -e "process.exit(Number(process.versions.node.split('.')[0]) < 22 ? 1 : 0)" >nul 2>&1 || set "NEEDS=%NEEDS% OpenJS.NodeJS.LTS"
where gh.exe >nul 2>&1 || set "NEEDS=%NEEDS% GitHub.cli"
if /i "%~1"=="--verify" goto verify
if defined NEEDS goto dependencies
%MLPY% scripts\windows_runner.py --install
if errorlevel 1 goto error
echo See private\windows-runner.log for progress.
echo To stop future PC scans run Remove-Market-Lab.cmd.
pause
exit /b 0
:verify
if defined NEEDS exit /b 2
%MLPY% scripts\windows_runner.py --help
exit /b %errorlevel%
:dependencies
echo Required packages to add or update: %NEEDS%
where winget.exe >nul 2>&1 || goto manual
choice /m "Install those packages with Windows Package Manager"
if errorlevel 2 goto manual
for %%A in (%NEEDS%) do winget install --exact --id %%A --source winget
echo Close this window and double-click Install-Market-Lab.cmd again.
pause
exit /b 0
:manual
echo Install Python 3.10+, Node 22+ and GitHub CLI. Open scripts\windows.md for help.
:error
echo Setup incomplete. Check the message above.
pause
exit /b 1
