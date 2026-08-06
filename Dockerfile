FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/ /app/backend/
COPY shared/ /app/shared/

RUN mkdir -p /data \
    && groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --home-dir /app --shell /usr/sbin/nologin app \
    && chown -R app:app /app /data

USER app

# ENTRYPOINT so CronJob/Compose can append args (e.g. --trigger cronjob)
ENTRYPOINT ["python", "-m", "backend.app.jobs.run_daily_alphasignal"]
CMD []
