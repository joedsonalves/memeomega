@echo off
REM MemeOmega - dashboard in one window, the hunt in this one.
setlocal
cd /d "%~dp0"

if not exist ".env" (
  echo No .env found. Copying .env.example - fill in whichever keys you have.
  copy ".env.example" ".env" >nul
)

echo.
python -m scripts.status
echo.

REM The dashboard runs in its own window so that closing it never stops the
REM collection - the data is the point, the screen is a convenience.
start "MemeOmega dashboard" cmd /c "python -m omega.web"
timeout /t 2 >nul
start "" http://localhost:8500

echo Starting the hunt. Ctrl+C stops it.
echo Dashboard: http://localhost:8500
echo.
python -m omega.runner --loop

endlocal
