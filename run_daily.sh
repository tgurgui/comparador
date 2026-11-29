#!/bin/bash
# Wrapper for cron: runs the daily scrape with the project's virtualenv.
# crontab -e  →  CRON_TZ=Europe/Madrid
#                0 6 * * * /Users/tonigurgui/Documents/DevLibs/comparador/run_daily.sh
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
exec .venv/bin/python run_daily.py "$@" >> logs/cron.log 2>&1
