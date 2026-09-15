@echo off
REM MemeOmega - shows where the hunt stands, then keeps hunting.
REM The status comes FIRST on purpose: opening the project should answer
REM "where am I" before anything starts scrolling.
setlocal
cd /d "%~dp0"

if not exist ".env" (
  echo No .env found. Copying .env.example - fill in whichever keys you have.
  copy ".env.example" ".env" >nul
)

echo.
python -m scripts.status
echo.
echo Starting the hunt. Ctrl+C stops it.
echo.
python -m omega.runner --loop

endlocal
