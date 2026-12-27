FROM python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UVICORN_WORKERS=1

WORKDIR /app

RUN apk upgrade --no-cache

COPY requirements.txt .
RUN pip install --upgrade pip "setuptools>=78.1.1" && \
    pip install --only-binary=:all: -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

RUN addgroup -S appgroup && adduser -S -D -H -G appgroup appuser
USER appuser

EXPOSE 8002

HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/health', timeout=3)" || exit 1

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8002 --workers ${UVICORN_WORKERS:-1}"]
