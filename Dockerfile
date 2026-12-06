FROM python:3.12-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /code
RUN apt-get update && apt-get install -y --no-install-recommends curl tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
COPY app ./app
RUN pip install .

# Test tools baked in (service `app-test`, profile "test"): no pip step per run. Force a rebuild: docker compose --profile test build app-test
FROM base AS test
RUN pip install pytest pytest-asyncio hypothesis pytest-timeout pytest-xdist

# Runtime image = last stage, so a plain `docker build .` / `docker compose up --build` is unchanged
FROM base AS runtime
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "5"]
