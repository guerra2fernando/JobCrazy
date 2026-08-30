FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Phase 6: Install Playwright Chromium for DDG/LinkedIn search layer
# The code imports Playwright lazily and skips gracefully if unavailable.
RUN playwright install --with-deps chromium

COPY packages/ /app/packages/
COPY apps/api/ /app/apps/api/

ENV PYTHONPATH="/app"

EXPOSE 8000

CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
