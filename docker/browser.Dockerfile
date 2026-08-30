FROM mcr.microsoft.com/playwright/python:v1.41.0-jammy

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY apps/api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir playwright && \
    playwright install chromium --with-deps

COPY packages/ /app/packages/
COPY apps/api/ /app/apps/api/
COPY workers/ /app/workers/

ENV PYTHONPATH="/app"

CMD ["python", "-m", "workers.browser.main", "--sqs"]
