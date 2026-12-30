@echo off
rem Prefer the Windows launcher if Python is installed without a PATH entry.
set "MLPY="
where py.exe >nul 2>&1 && py -3 -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1 && set "MLPY=py -3"
if defined MLPY exit /b 0
python -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1 && set "MLPY=python"
if defined MLPY exit /b 0
exit /b 1
