FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY packages/ /app/packages/
COPY apps/api/ /app/apps/api/
COPY workers/ /app/workers/

ENV PYTHONPATH="/app"

# Overridden at container launch: workers.scoring.main | workers.application.main | workers.discovery.main
CMD ["python", "-m", "workers.scoring.main"]
