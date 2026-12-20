# Production image for the API (Cloud Run). Build from the repo root:
#   docker build -f apps/api/Dockerfile -t tnc-api apps/api
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

COPY pyproject.toml ./
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN pip install .

RUN useradd --system --uid 10001 tnc
USER tnc

# Cloud Run sets PORT. RUN_MIGRATIONS=true applies Alembic migrations before the server starts
# (the deploy workflow sets it for staging only; production migrates in a separate step).
ENV PORT=8080
EXPOSE 8080
CMD ["sh", "-c", "if [ \"$RUN_MIGRATIONS\" = \"true\" ]; then alembic upgrade head; fi; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
