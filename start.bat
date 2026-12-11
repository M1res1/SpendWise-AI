@echo off
rem SpendWise: start everything in Docker with one double-click.
rem Database + backend (fine-tuned LLM, on the GPU if there is one) + dashboard + Telegram bot.
setlocal
cd /d "%~dp0"
title SpendWise

rem ---- Docker running? Start Docker Desktop if not.
rem (ping = a delay that also works without a console; `timeout` does not)
docker info >nul 2>&1
if errorlevel 1 (
    echo Starting Docker Desktop...
    if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
    for /l %%i in (1,1,60) do (
        ping -n 4 127.0.0.1 >nul
        docker info >nul 2>&1 && goto docker_ok
    )
    echo.
    echo Docker is not running. Install / start Docker Desktop and try again.
    pause
    exit /b 1
)
:docker_ok

if not exist .env (
    copy .env.example .env >nul
    echo Created .env from .env.example - edit it to set a password and BOT_TOKEN.
)

rem ---- NVIDIA GPU? Then give it to the backend.
set FILES=-f docker-compose.yml
nvidia-smi >nul 2>&1 && set FILES=-f docker-compose.yml -f docker-compose.gpu.yml
if "%FILES%"=="-f docker-compose.yml" (echo No NVIDIA GPU found: the AI model runs on the CPU.) else (echo NVIDIA GPU found: the AI model runs on the GPU.)

echo.
echo Building and starting SpendWise. The first time this takes a while (downloads).
docker compose %FILES% up -d --build
if errorlevel 1 (
    echo.
    echo Docker could not start SpendWise. See the messages above.
    pause
    exit /b 1
)

echo.
echo Waiting for the API...
for /l %%i in (1,1,120) do (
    curl -s -o nul http://127.0.0.1:8000/health && goto api_ok
    ping -n 3 127.0.0.1 >nul
)
echo The API did not answer. Logs: docker compose logs backend
pause
exit /b 1
:api_ok

start "" http://localhost:8501
echo.
echo  ==============================================================
echo   SpendWise is running
echo   Dashboard     http://localhost:8501   (opened in your browser)
echo   API docs      http://localhost:8000/docs
echo   Telegram bot  on if BOT_TOKEN is set in .env
echo   Mini App      /dashboard in the bot, if NGROK_AUTHTOKEN is set in .env
echo                 (tunnel address: http://localhost:4040)
echo   Stop          double-click stop.bat
echo  ==============================================================
echo  The AI model loads in the background (~20 s). It keeps running
echo  after you close this window.
echo.
pause
