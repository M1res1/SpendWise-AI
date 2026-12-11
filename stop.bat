@echo off
rem SpendWise: stop everything (the data is kept).
cd /d "%~dp0"
docker compose stop
echo.
echo SpendWise stopped. Your data is kept; start.bat starts it again.
pause
