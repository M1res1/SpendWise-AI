#!/usr/bin/env sh
# SpendWise: start everything in Docker with one command (macOS / Linux).
set -e
cd "$(dirname "$0")"

if ! docker info >/dev/null 2>&1; then
    echo "Docker is not running. Start Docker and try again."
    exit 1
fi
[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example (set a password and BOT_TOKEN)."; }

FILES="-f docker-compose.yml"
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi >/dev/null 2>&1; then
    FILES="$FILES -f docker-compose.gpu.yml"
    echo "NVIDIA GPU found: the AI model runs on the GPU."
else
    echo "No NVIDIA GPU found: the AI model runs on the CPU."
fi

echo "Building and starting SpendWise (the first time this takes a while)..."
docker compose $FILES up -d --build

printf "Waiting for the API"
i=0
until curl -s -o /dev/null http://127.0.0.1:8000/health; do
    i=$((i + 1))
    [ $i -gt 120 ] && { echo; echo "The API did not answer. Logs: docker compose logs backend"; exit 1; }
    printf "."; sleep 2
done
echo
echo "SpendWise is running: dashboard http://localhost:8501 , API http://localhost:8000/docs"
echo "Telegram Mini App: /dashboard in the bot (needs NGROK_AUTHTOKEN in .env; tunnel: http://localhost:4040)"
echo "Stop: ./stop.sh"
(command -v open >/dev/null && open http://localhost:8501) || (command -v xdg-open >/dev/null && xdg-open http://localhost:8501) || true
