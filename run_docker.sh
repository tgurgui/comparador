#!/bin/bash
# Wrapper for cron on the Linux server: runs the daily scrape inside Docker.
# crontab -e  →  0 6 * * * /ruta/al/comparador/run_docker.sh
# Extra arguments go to run_daily.py (e.g. ./run_docker.sh --only aldi).
set -euo pipefail
cd "$(dirname "$0")"
set -a
[ -f .env ] && . ./.env
set +a
DATA="${COMPARADOR_DATA:-./data}"
# Create the folders as the host user; otherwise Docker would create them as root.
mkdir -p "$DATA/db" "$DATA/captures" "$DATA/logs" "$DATA/entrades/mercadona" "$DATA/entrades/bonpreu" "$DATA/entrades/consum"
exec docker compose run --rm -T comparador python run_daily.py "$@" >> "$DATA/logs/cron.log" 2>&1
