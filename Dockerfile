# Image for running the price comparator on a Linux server.
# Data (database, captures, logs, manual-import inbox) lives in /data, mounted from the host.
FROM python:3.12-slim

# tzdata so local time (dates of captures and runs) is Barcelona time.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

ENV TZ=Europe/Madrid \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    COMPARADOR_DB=/data/db/preus.db \
    COMPARADOR_CAPTURES=/data/captures \
    COMPARADOR_LOGS=/data/logs \
    COMPARADOR_ENTRADES=/data/entrades

WORKDIR /app

# Dependencies first (read from pyproject.toml), so code changes don't reinstall them.
COPY pyproject.toml ./
RUN pip install --no-cache-dir $(python -c "import tomllib; print(' '.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))")

# The code runs from /app (not installed as a package).
COPY scrapers ./scrapers
COPY importers ./importers
COPY matching ./matching
COPY db/__init__.py db/store.py db/schema.sql ./db/
COPY analysis ./analysis
COPY web ./web
COPY run_daily.py ./

VOLUME ["/data"]

# Default: the daily run. Other commands: docker compose run --rm comparador python -m analysis.compare
# The web server is the "web" service in docker-compose.yml (python -m web).
CMD ["python", "run_daily.py"]
