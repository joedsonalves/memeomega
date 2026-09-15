@echo off
REM Runs the traps as tests. Every one of them is a mistake that already happened.
setlocal
cd /d "%~dp0"
python -m pytest -q
pause
endlocal
