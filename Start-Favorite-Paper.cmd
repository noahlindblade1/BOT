@echo off
setlocal
cd /d "%~dp0"
where node.exe >nul 2>nul || goto missing
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 22 ? 0 : 1)" || goto missing
node scripts\start.mjs --favorite
if errorlevel 1 goto failed
exit /b 0

:missing
echo Install Node.js 22 or newer, then run this script again.
:failed
pause
exit /b 1
